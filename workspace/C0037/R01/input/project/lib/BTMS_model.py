# A library for BTMS modelling. This includes the 0D and 1D thermal solvers for battery temperature prediction under different cooling conditions.
# The BTMS could be air-cooled, liquid-cooled, or phase change material (PCM) cooled. 

import numpy as np
import matplotlib.pyplot as plt
import scipy.optimize as opt
import copy

# Žukauskas Nusellet correlation for natural convection from a horizontal cylinder, which uses air as working fluid. 
# eps is the correction factor for the Nusselt number, which can be selected based on the battery arrangement (in terms of number of columns) and Reynolds number using the select_correction_factor function defined below.
def zukauskas_nusellet(Re, Pr, *args):
    '''
    Calculate the Nusselt number for natural convection from a horizontal cylinder using the Žukauskas Nusellet correlation.
    Found eq. 19 in [[parkpark2025RefinedAircooled]].
    Parameters:
    Re: Reynolds number
    Pr: Prandtl number
    args: additional arguments for the correlation (e.g., correction factor)
    Returns:
    Nu: Nusselt number

    '''
    eps = args[0]  # correction factor for the Nusselt number
    Pr_s = args[1]  # Prandtl number at the surface temperature

    if Re > 0 and Re < 500:
       Nu = eps * 1.04 * (Re ** 0.4) * (Pr ** 0.36) * (Pr / Pr_s) ** 0.25
    elif Re >= 500 and Re < 1000:
        Nu = eps * 0.71 * (Re ** 0.5) * (Pr ** 0.36) * (Pr / Pr_s) ** 0.25
    elif Re >= 1000 and Re < 2e5:
        Nu = eps * 0.193 * (Re ** 0.62) * (Pr ** 0.36) * (Pr / Pr_s) ** 0.25
    else:
        Nu = eps * 0.027 * (Re ** 0.8) * (Pr ** 0.36) * (Pr / Pr_s) ** 0.25
        
    return Nu

# select the correction factor based on battery arrangement (in terms of number of columns) and Reynolds number
def select_correction_factor(no_col, Re):
    """
    Return correction factor eps for tube bank/cell-column arrangements.

    Data source (from your referenced table):
    - 1e2 < Re < 1e3
    - Re > 1e3
    with columns 1..9.

    Parameters
    ----------
    no_col : int
        Number of columns in the battery arrangement (1 to 9).
    Re : float
        Reynolds number based on battery diameter.

    Returns
    -------
    float
        Correction factor eps.
    """
    if no_col < 1:
        raise ValueError("no_col must be >= 1")

    # Clamp to available tabulated range [1, 9].
    col = int(round(no_col))
    col = max(1, min(9, col))
    idx = col - 1

    eps_1e2_to_1e3 = [0.832, 0.874, 0.914, 0.939, 0.955, 0.963, 0.970, 0.976, 0.980]
    eps_gt_1e3 = [0.619, 0.758, 0.840, 0.897, 0.923, 0.942, 0.954, 0.965, 0.971]

    # Piecewise selection with linear blending across the transition region.
    if Re <= 1e2:
        eps = eps_1e2_to_1e3[idx]
    elif Re < 1e3:
        eps = eps_1e2_to_1e3[idx]
    elif Re > 1e3:
        eps = eps_gt_1e3[idx]
    else:  # Re == 1e3
        eps = 0.5 * (eps_1e2_to_1e3[idx] + eps_gt_1e3[idx])

    return eps

def liquid_nusselt_number(Re, Pr, heating=True, *, length_over_diameter=None):
    """
    Mean liquid Nusselt number for a circular tube.

    Provide L/D_h for the laminar Gnielinski correlation with uniform wall
    heat flux and simultaneous development of velocity and temperature.
    L is the physical or effective pass length, independent of mesh spacing.
    Without L/D_h, retain the fully developed uniform-flux value (4.36).
    Interpolate from Re = 2300 to Dittus-Boelter at Re = 4000.
    The heating flag only controls the Dittus-Boelter exponent.

    VDI Heat Atlas (2010), G1, Heat Transfer in Pipe Flow.
    C0017 uses an equivalent pass length to represent redevelopment after the U-bends.
    """
    Re = float(Re)
    Pr = float(Pr)
    if not np.isfinite(Re) or not np.isfinite(Pr) or Re <= 0 or Pr <= 0:
        raise ValueError("Re and Pr must be finite and positive.")

    if length_over_diameter is not None:
        length_over_diameter = float(length_over_diameter)
        if not np.isfinite(length_over_diameter) or length_over_diameter <= 0:
            raise ValueError("L/D_h must be finite and positive.")

    def Nu_laminar(Re_value):
        if length_over_diameter is None:
            return 4.36
        Gz = Re_value * Pr / length_over_diameter
        Nu_thermal_entry = 1.953 * Gz ** (1.0 / 3.0)
        Nu_velocity_entry = 0.924 * Pr ** (1.0 / 3.0) * (Re_value / length_over_diameter) ** 0.5
        Nu_gnielinski = (
            4.364**3 + 0.6**3 + (Nu_thermal_entry - 0.6)**3 + Nu_velocity_entry**3
        ) ** (1.0 / 3.0)
        return 1.20 * Nu_gnielinski  # Empirical correction for developing laminar flow.

    def Nu_DB(Re_value):
        n = 0.4 if heating else 0.3
        return 0.023 * (Re_value ** 0.8) * (Pr ** n)

    if Re < 2300:
        return Nu_laminar(Re)
    if Re >= 4000:
        return Nu_DB(Re)

    Nu_2300 = Nu_laminar(2300.0)
    Nu_4000 = Nu_DB(4000.0)
    weight = (Re - 2300.0) / (4000.0 - 2300.0)
    return Nu_2300 + weight * (Nu_4000 - Nu_2300)


def liquid_nusselt_number_rect_channel(W_channel, H_channel):
    """
    Nusselt number for fully developed laminar flow
    in a rectangular liquid-cooling channel with
    three heated walls and one adiabatic wall.

    The bottom wall and two side walls participate
    in heat transfer, while the top wall is adiabatic.

    The aspect ratio is defined as:

        beta = min(W_channel, H_channel)
               / max(W_channel, H_channel)

    Parameters
    ----------
    W_channel : float
        Rectangular-channel width, m.
    H_channel : float
        Rectangular-channel height, m.

    Returns
    -------
    float
        Nusselt number for three-sided heat transfer.
    """

    W_channel = float(W_channel)
    H_channel = float(H_channel)

    if W_channel <= 0 or H_channel <= 0:
        raise ValueError(
            "W_channel and H_channel must be positive."
        )

    beta = (
        min(W_channel, H_channel)
        / max(W_channel, H_channel)
    )

    Nu = 8.235 * (
        1.0
        - 1.883 * beta
        + 3.767 * beta**2
        - 5.814 * beta**3
        + 5.361 * beta**4
        - 2.0 * beta**5
    )

    return Nu

# solve coolant temperture distribution using a 1D finite difference approach along the flow direction

def cal_energy_balance(T_dist, args):  
    
    num_seg_bat = args.get("num_seg_bat")
    num_seg_cool = len(T_dist) - num_seg_bat
    dt = args.get("dt")
        
    T_cool_pre = args.get("T_cool_pre")
    T_bat_pre = args.get("T_bat_pre")
    u_cool_in = args.get("u_cool_in")
    p_cool = args.get("p_cool")
    fluid_cool = args.get("fluid_cool")
    A_HT_seg = args.get("A_HT_seg") # heat transfer area for each segment
    A_cool_cs = args.get("A_cool_cs")
    m_bat = args.get("m_bat")
    cp_bat = args.get("cp_bat")
    D_bat = args.get("D_bat")
    T_cool_in = args.get("T_cool_in")
    is_cool = args.get("is_cool")
    htc_cool = args.get("htc_cool") # use constant heat transfer coefficient for simplicity; adjust as needed
    cp_cool = args.get("cp_cool") # use constant specific heat capacity for simplicity; adjust as needed
    rho_cool = args.get("rho_cool") # use constant density for simplicity; adjust as needed
    Q_gen = args.get("Q_gen")
    cell_to_cool_map = args.get("cell_to_cool_map")
    num_cell_seg = args.get("num_cell_seg", 1.0)   
    debug = args.get("debug", False)
    upwind_scheme = args.get("upwind_scheme", False)
    
    # The T_dist variable contains the temperature for both coolant and battery for each segment along the flow path
    
    T_cool = T_dist[0:num_seg_cool]  # the first half: coolant temperature distribution along the flow path, this is the variable we want to solve for in the optimization solver
    T_bat = T_dist[num_seg_cool:] # the second half   
         
    
    Q_cool_HT = np.zeros(num_seg_bat)  # the convective heat transfer from the battery to the coolant for each segment
    Q_cool_change = np.zeros(num_seg_bat)  # the change of heat capacity of the coolant 
    Q_bat = np.zeros(num_seg_bat)  # battery internal energy change 

    for i in range(num_seg_bat): 

        Qdot_cool_HT_seg = 0 # heat transfer for this segment
        Qdot_cool_change_seg = 0 # change of heat capacity for this segment of the coolant
        if cell_to_cool_map is None:
            i_cool_seg = (i,)

        else:
            i_cool_seg = cell_to_cool_map[i]

        T_seg = []  # store the coolant temperatures for this battery segment
        A_HT_seg_all = [] 
        
        for seg in i_cool_seg:
            
            if not seg: pass # skip if no corresponding coolant segment for this battery segment
            
            T_cool_seg_in = T_cool_in if seg == 0 else T_cool[seg-1]  # inlet coolant temperature for this segment
            T_cool_seg_out = T_cool[seg]  # outlet coolant temperature for this segment
            
            if upwind_scheme:
                T_cool_bar = T_cool_seg_in 
                T_seg.append(T_cool_seg_in)
            else:
                T_cool_bar = (T_cool_seg_in + T_cool_seg_out) / 2
                T_seg.append(T_cool_seg_in)
                T_seg.append(T_cool_seg_out)
            
            A_HT_seg_all.append(A_HT_seg)     
                  
            Qdot_cool_change_seg += u_cool_in * A_cool_cs * rho_cool * cp_cool * (T_cool_seg_out - T_cool_seg_in) # heat added to or removed from the coolant for this segment
  
        # convective heat transfer on the cooling side
        if not is_cool:
            Qdot_cool_HT_seg = 0
        else:    
            if debug and T_bat[i] < T_cool_bar:
                print(f"Segment {i}: T_bat = {T_bat[i]}, T_cool_bar = {T_cool_bar}, cooling skipped because T_bat <= T_cool_bar")
            # Q_cool_HT_seg = 0
            Qdot_cool_HT_seg = htc_cool[i] * sum(A_HT_seg_all) * (T_bat[i] - np.mean(T_seg))  # use the average temperature between the current and inlet coolant temperature for heat transfer calculation
        
        
        if(debug):
            print(f"u_cool_in = {u_cool_in}, A_cool_cs = {A_cool_cs}, rho_cool = {rho_cool}, cp_cool = {cp_cool}, T_cool_seg_out = {T_cool_seg_out}, T_cool_seg_in = {T_cool_seg_in}")
            print(f"Qdot_cool_HT_seg = {Qdot_cool_HT_seg}, Qdot_cool_change_seg = {Qdot_cool_change_seg}")
            
        dT_bat = T_bat[i] - T_bat_pre[i]  # change in battery temperature 
        
        if debug:
            print(f"Segment {i}: Q_gen = {Q_gen}, Q_cool_HT = {Q_cool_HT}, dT_bat = {dT_bat}; T_bat_cur = {T_bat}, T_cool_bar = {T_cool_bar}")  # debug print for power generation, cooling power, and battery temperature change for this segment

        Q_cool_HT[i] = Qdot_cool_HT_seg * dt  # store the calculated convective heat transfer for this segment
        Q_cool_change[i] = Qdot_cool_change_seg * dt  # 
        Q_bat[i] = m_bat * num_cell_seg * cp_bat * dT_bat
        
    return Q_cool_HT, Q_cool_change, Q_bat

def cal_power_residual(T_dist, args):
    
    Q_cool_HT, Q_cool_change, Q_bat = cal_energy_balance(T_dist, args)

    num_seg = args.get("num_seg")
    num_cell_seg = args.get("num_cell_seg", 1.0)
    cal_residual = args.get("cal_residual", False)    

    Q_gen = args.get("Q_gen") * num_cell_seg * np.ones(num_seg) # assuming constant power generation for simplicity; adjust as needed

    
    res_bat = Q_gen - Q_bat - Q_cool_HT

    # Coolant energy balance residual:
    # Q_cool_HT = Q_cool_change
    res_cool = Q_cool_HT - Q_cool_change
    
    # residual = np.zeros(num_seg)
    # **IMPORTANT** - 2026-09-08
    # Use this one instead. The following that let least_squares handle the squaring internally would result in a prediction error in T_min
    # To comply with other cases, I add a sum_residual flag to control whether to return the sum of squared residuals or the raw residuals.
    if(cal_residual):
        residual = res_bat**2 + res_cool**2 
        # The solver is too stiff. It is better to replace it with the one below
        return residual
        
    # Return raw residuals. least_squares will square them internally.
    return np.concatenate((res_bat, res_cool))

def solve_coolant_temperature_distribution(args, cal_residual = False, tol=1e-6, maxiter=1000, debug=False):
    
    T_bat_pre = args.get("T_bat_pre")
    num_seg = len(T_bat_pre)    
    T_cool_in = args.get("T_cool_in")
    is_cool = args.get("is_cool")
    Q_gen = args.get("Q_gen")
    dt = args.get("dt")
    m_bat = args.get("m_bat")
    cp_bat = args.get("cp_bat") 
    args["debug"] = debug
    args["cal_residual"] = cal_residual    

    # Non-cooling period:
    # Do not solve coolant temperature distribution with least_squares.
    # Coolant temperature remains equal to inlet air temperature.
    # Battery temperature is updated only by internal heat generation.
    if not is_cool:
        T_cool = np.ones(num_seg) * T_cool_in
        T_bat = T_bat_pre + Q_gen * dt / (m_bat * cp_bat)
        return np.concatenate((T_cool, T_bat))
    
    T_cool_out = args.get("T_cool_out") # expected outlet coolant temperature
    T_cool_pre = args.get("T_cool_pre")

    # Use previous time-step coolant temperature as the initial guess.
    # If it is unavailable or invalid, fall back to the original linear guess.
    if T_cool_pre is not None and np.all(np.isfinite(T_cool_pre)):
        T_cool = copy.deepcopy(T_cool_pre)
    else:
        T_cool = np.linspace(T_cool_in, T_cool_out, num_seg + 1)[1:]

    # Keep the initial guess within the lower bound.
    T_cool = np.maximum(T_cool, T_cool_in + 1e-8)

    # Use previous battery temperature as the initial guess.
    T_bat = copy.deepcopy(T_bat_pre)

    T_dist = np.concatenate((T_cool, T_bat))
    
    if debug:
        print(f"Initial guess for {len(T_cool)} coolant temperatures along the flow path: {T_cool}")

    num_solutions = len(T_dist)

    upper_bound = np.ones(num_solutions) * (T_cool_in + 300)
    lower_bound = np.ones(num_solutions) * T_cool_in
    
    res = opt.least_squares(        
        cal_power_residual, 
        T_dist, 
        args=([args]), 
        method ='trf', 
        verbose=2 if debug else 0,
        ftol=tol, 
        max_nfev=maxiter,
        bounds=(lower_bound, upper_bound)
    )
    
    # output the battery temperature and coolant temperature distribution for debugging

    if debug:
        print("Optimization success:", res.success)
        print("Final residual:", res.fun)        
        print("Optimized coolant temperatures:", res.x)
    
    return res.x




# =============================================================================
# Auxiliary power and BTMS mass estimation
# =============================================================================
# Note:
# For liquid cooling, the auxiliary power and BTMS mass are calculated
# for the complete liquid-cooling system.
#
# The hydraulic pressure drop is evaluated using the flow conditions
# in one representative parallel channel, while pump power is calculated
# using the total coolant flow rate through all parallel channels.
def cal_friction_factor(Re):
    Re = float(Re)

    if Re <= 0:
        raise ValueError("Re must be positive for friction-factor calculation.")

    if Re < 2300.0:
        return 64.0 / Re

    if Re >= 4000.0:
        return 0.3164 * Re ** (-0.25)

    f_laminar = 64.0 / 2300.0
    f_turbulent = 0.3164 * 4000.0 ** (-0.25)
    weight = (Re - 2300.0) / (4000.0 - 2300.0)

    return f_laminar + weight * (f_turbulent - f_laminar)

def cal_friction_factor_rect_channel(Re,W_channel,H_channel,):
    """
    Darcy friction factor for fully developed laminar flow
    in a rectangular channel.

    The aspect ratio is defined as:

        beta = min(W_channel, H_channel)
               / max(W_channel, H_channel)

    The Darcy friction factor is:

        f = 96 / Re * (
            1
            - 1.3553 * beta
            + 1.9467 * beta**2
            - 1.7012 * beta**3
            + 0.9564 * beta**4
            - 0.2537 * beta**5
        )
  
    """

    Re = float(Re)
    W_channel = float(W_channel)
    H_channel = float(H_channel)



    beta = (
        min(W_channel, H_channel)
        / max(W_channel, H_channel)
    )

    f = 96.0 / Re * (
        1.0
        - 1.3553 * beta
        + 1.9467 * beta**2
        - 1.7012 * beta**3
        + 0.9564 * beta**4
        - 0.2537 * beta**5
    )

    return f




def cal_btms_aux_power(args, friction_factor=None):
    """
    Calculate BTMS auxiliary power and energy consumption.

    Liquid cooling:
        The pressure drop is calculated using one representative
        parallel channel, while the pump power is calculated using
        the total coolant flow rate through all parallel channels.

    Air cooling:
        The pressure drop is calculated using one representative
        airflow path, while the fan power is calculated using the
        total airflow rate through all parallel airflow domains.
    """

    fluid_cool = str(args["fluid_cool"]).lower()
    operation_time = float(args.get("operation_time", 0.0))
    K_minor = float(args.get("K_minor", 0.0))

    # ==========================================================
    # Liquid cooling
    # ==========================================================
    if fluid_cool == "water":

        rho = float(args["rho_cool"])
        mu = float(args["mu_cool"])
        A_cs = float(args["A_cool_cs"])
        Dh = float(args["D_channel"])
        L = float(args["L_channel"])
        m_dot_total = float(args["m_dot_total"])
        num_channel = int(args.get("num_channel", args.get("num_channels")))
        efficiency = float(args.get("pump_efficiency", 0.35))

        m_dot_channel = m_dot_total / num_channel
        u = m_dot_channel / (rho * A_cs)

        V_dot_channel = m_dot_channel / rho
        V_dot_total = m_dot_total / rho

    # ==========================================================
    # Air cooling
    # ==========================================================
    elif fluid_cool == "air":

        rho = float(args["rho_cool"])
        mu = float(args["mu_cool"])
        u = float(args["u_cool_in"])
        A_cs = float(args["A_cool_cs"])
        Dh = float(args["D_channel"])
        L = float(args["L_channel"])
        num_channel = int(args.get("num_channel", args.get("num_channels", 1)))
        efficiency = float(args.get("fan_efficiency", 0.35))

        V_dot_channel = u * A_cs
        V_dot_total = num_channel * V_dot_channel

        m_dot_channel = rho * V_dot_channel
        m_dot_total = rho * V_dot_total

    # ==========================================================
    # Reynolds number
    # ==========================================================
    Re = rho * u * Dh / mu

    # ==========================================================
    # Friction factor
    # ==========================================================

    if friction_factor is None:
        raise ValueError(
             "friction_factor must be provided for auxiliary-power calculation."
        )

    f = float(friction_factor)

    if f <= 0:
        raise ValueError(
            "friction_factor must be positive."
        )


    # ==========================================================
    # Pressure drop
    # ==========================================================
    dynamic_pressure = 0.5 * rho * u**2

    delta_p_major = f * (L / Dh) * dynamic_pressure
    delta_p_minor = K_minor * dynamic_pressure
    delta_p = delta_p_major + delta_p_minor

    # ==========================================================
    # Auxiliary power and energy
    # ==========================================================
    P_aux_W = delta_p * V_dot_total / efficiency
    E_aux_J = P_aux_W * operation_time

    return {
        "Re": Re,
        "friction_factor": f,
        "u_cool_in_m_s": u,
        "delta_p_major_Pa": delta_p_major,
        "delta_p_minor_Pa": delta_p_minor,
        "delta_p_Pa": delta_p,
        "m_dot_total_kg_s": m_dot_total,
        "m_dot_channel_kg_s": m_dot_channel,
        "V_dot_total_m3_s": V_dot_total,
        "V_dot_channel_m3_s": V_dot_channel,
        "num_channel": num_channel,
        "P_aux_W": P_aux_W,
        "E_aux_J": E_aux_J,
    }

# Calculate the total mass of the liquid-cooling BTMS, including the cold plate, coolant, pump, and pipes.
# N_c is used to scale the coolant volume to the full module.
# Calculate the total mass of BTMS according to cooling type.
def cal_btms_mass(args):

    fluid_cool = str(args["fluid_cool"]).lower()
    return_components = bool(args.get("return_components", False))

    # ==========================================================
    # Air cooling BTMS
    # ==========================================================
    if fluid_cool == "air":

        m_fan = float(args.get("m_fan", 0.0))
        m_BTMS_kg = m_fan

        if return_components:
            return {
                "m_BTMS_kg": m_BTMS_kg,
                "m_fan_kg": m_fan,
            }

        return m_BTMS_kg

    # ==========================================================
    # Liquid cooling BTMS
    # ==========================================================
    elif fluid_cool == "water":

        rho_cool = float(args["rho_cool"])
        rho_plate = float(args["rho_plate"])

        L_channel = float(args["L_channel"])
        W_plate = float(args["W_plate"])

        A_cool_cs = float(args["A_cool_cs"])
        H_channel = float(args["H_channel"])
        H_bottom = float(args.get("H_bottom", 2.0e-3))

        num_channel = int(args.get("num_channel", args.get("num_channels")))

        m_pump = float(args.get("m_pump", 0.0))
        m_pipe = float(args.get("m_pipe", 0.0))

        # The cover-plate thickness is neglected.
        H_plate = H_channel + H_bottom

        # Total external volume of the cold plate.
        V_plate_original = W_plate * L_channel * H_plate

        # Total coolant volume inside all parallel channels.
        V_coolant_total = num_channel * A_cool_cs * L_channel

        # Remaining aluminium volume after subtracting the channels.
        V_aluminium = V_plate_original - V_coolant_total

        if V_aluminium < 0:
            raise ValueError("The coolant-channel volume exceeds the cold-plate volume.")

        m_plate = rho_plate * V_aluminium
        m_coolant = rho_cool * V_coolant_total
        m_BTMS_kg = m_plate + m_coolant + m_pump + m_pipe

        if return_components:
            return {
                "m_BTMS_kg": m_BTMS_kg,
                "m_plate_kg": m_plate,
                "m_coolant_kg": m_coolant,
                "m_pump_kg": m_pump,
                "m_pipe_kg": m_pipe,
                "L_channel_m": L_channel,
                "W_plate_m": W_plate,
                "H_channel_m": H_channel,
                "H_bottom_m": H_bottom,
                "H_plate_m": H_plate,
                "V_plate_original_m3": V_plate_original,
                "V_coolant_total_m3": V_coolant_total,
                "V_aluminium_m3": V_aluminium,
                "num_channel": num_channel,
            }

        return m_BTMS_kg

    else:

        raise ValueError(
            f"Unsupported cooling type: {fluid_cool}. "
            "Only 'air' and 'water' are supported."
        )

def cal_air_fan_supplement_power(args):

    rho_air = float(args["rho_air"])
    mu_air = float(args["mu_air"])
    V_air_in = float(args["V_air_in"])
    V_x = float(args["V_x"])
    D_bat = float(args["D_bat"])
    N_c = int(args["N_c"])
    A_in = float(args["A_in"])
    fan_efficiency = float(args["fan_efficiency"])

    C_rec = 0.30
    ST_over_D = 1.25
    chi = 1.0



    # Park staggered-cell geometry
    S_T = ST_over_D * D_bat
    V_max = S_T / (S_T - D_bat) * V_air_in

    # Reynolds number
    Re_D = rho_air * V_max * D_bat / mu_air

    # Park friction factor for S_T / D = 1.25
    f_park = 265.4245 * Re_D ** (-1.0482) + 0.0807

    # Battery-array pressure drop
    dynamic_pressure_max = 0.5 * rho_air * V_max**2
    delta_p_battery = N_c * f_park * chi * dynamic_pressure_max

 
    delta_p_required = delta_p_battery

    # Available ram-air pressure
    delta_p_ram = C_rec * 0.5 * rho_air * V_x**2

    # Fan supplementary pressure rise
    delta_p_fan = max(0.0, delta_p_required - delta_p_ram)

    # Full-module volumetric airflow rate
    V_dot_air = A_in * V_air_in

    # Supplementary fan power
    P_fan_W = delta_p_fan * V_dot_air / fan_efficiency

    # Critical horizontal velocity
    V_x_critical = np.sqrt(2.0 * delta_p_required / (C_rec * rho_air))

    # Fan operating state
    fan_required = delta_p_fan > 0.0

    return {
        "V_air_in_m_s": V_air_in,

        "V_x_m_s": V_x,
        "V_max_m_s": V_max,
        "S_T_m": S_T,
        "ST_over_D": ST_over_D,
        "Re_D": Re_D,
        "friction_factor_park": f_park,
        "delta_p_battery_Pa": delta_p_battery,

        "delta_p_required_Pa": delta_p_required,
        "delta_p_ram_Pa": delta_p_ram,
        "delta_p_fan_Pa": delta_p_fan,
        "V_dot_air_m3_s": V_dot_air,
        "P_fan_W": P_fan_W,
        "V_x_critical_m_s": V_x_critical,
        "fan_required": fan_required,
    }

def cal_air_bottom_plate_mass(D_bat, s_gap, N_c, N_r, t_plate=2.0e-3, rho_plate=2700.0):
    """
    Calculate only the bottom-plate mass of the air-cooled battery module.

    This function calculates the mass of the aluminium bottom support plate only.
    It does not include the mass of the fan, cell holders, enclosure, ducts,
    wiring, fasteners, or other air-cooling-system components.

    The battery-cell spacing is simplified as:

        S_D = S_T = S_L = D_bat + s_gap

    where:
        S_D : diagonal cell pitch, m
        S_T : transverse cell pitch, m
        S_L : longitudinal cell pitch, m

    The bottom plate is assumed to exactly cover the footprint of the complete
    battery-cell array.

    Parameters
    ----------
    D_bat : float
        Battery-cell diameter, m.
    s_gap : float
        Surface-to-surface spacing between adjacent battery cells, m.
    N_c : int
        Number of battery cells along the airflow direction.
    N_r : int
        Number of battery cells in the transverse direction.
    t_plate : float, optional
        Bottom-plate thickness, m. Default is 2 mm.
    rho_plate : float, optional
        Bottom-plate material density, kg/m3. Default is 2700 kg/m3 for aluminium.

    Returns
    -------
    float
        Bottom-plate mass, kg.
    """

    D_bat = float(D_bat)
    s_gap = float(s_gap)
    N_c = int(N_c)
    N_r = int(N_r)
    t_plate = float(t_plate)
    rho_plate = float(rho_plate)

    S_D = D_bat + s_gap
    S_T = D_bat + s_gap
    S_L = D_bat + s_gap

    L_plate = D_bat + (N_c - 1) * S_L
    W_plate = D_bat + (N_r - 1) * S_T

    V_plate = L_plate * W_plate * t_plate
    m_plate = rho_plate * V_plate

    return m_plate

# Component-level liquid-air radiator, air path and coldplate recurrence.
from types import SimpleNamespace
import math
from scipy.optimize import brentq


def radiator_geometry(parameters):

    # Layer-pair count N and overall core dimensions (m).
    N = parameters.layers
    assert N == round(N) and N >= 2
    geometry = SimpleNamespace()
    geometry.height = N * (parameters.airFinHeight + parameters.liquidFinHeight) + (2 * N + 1) * parameters.wallThickness
    geometry.volume = parameters.width * parameters.depth * geometry.height

    # Fin counts, actual pitches and clearances (m).
    geometry.airFinCount = max(1, math.floor(parameters.width / parameters.airFinPitch))
    geometry.liquidFinCount = max(1, math.floor(parameters.depth / parameters.liquidFinPitch))
    geometry.airPitch = parameters.width / geometry.airFinCount
    geometry.liquidPitch = parameters.depth / geometry.liquidFinCount
    geometry.airClear = geometry.airPitch - parameters.airFinThickness
    geometry.liquidClear = geometry.liquidPitch - parameters.liquidFinThickness
    assert geometry.airClear > 0 and geometry.liquidClear > 0

    # Air-fin symbols: clearance s, height h, length l, thickness t (m).
    s_a = geometry.airClear
    h_a = parameters.airFinHeight
    l_a = parameters.airFinLength
    t_a = parameters.airFinThickness

    # Free-flow areas (m2) and hydraulic diameters (m).
    geometry.airFreeArea = N * h_a * s_a * geometry.airFinCount
    geometry.liquidFreeArea = N * parameters.liquidFinHeight * geometry.liquidClear * geometry.liquidFinCount
    geometry.airDh = 4 * s_a * h_a * l_a / (2 * (s_a * l_a + h_a * l_a + t_a * h_a) + t_a * s_a)
    geometry.liquidDh = 2 * geometry.liquidClear * parameters.liquidFinHeight / (geometry.liquidClear + parameters.liquidFinHeight)

    # Heat-transfer areas (m2).
    geometry.wallArea = (2 * N - 1) * parameters.width * parameters.depth
    geometry.airFinArea = 2 * N * geometry.airFinCount * h_a * parameters.depth
    geometry.liquidFinArea = 2 * N * geometry.liquidFinCount * parameters.liquidFinHeight * parameters.width
    geometry.airBaseArea = geometry.wallArea * (1 - t_a / geometry.airPitch)
    geometry.liquidBaseArea = geometry.wallArea * (1 - parameters.liquidFinThickness / geometry.liquidPitch)

    # Void and solid volumes (m3).
    geometry.airVoid = geometry.airFreeArea * parameters.depth
    geometry.liquidVoid = geometry.liquidFreeArea * parameters.width
    geometry.solidVolume = geometry.volume - geometry.airVoid - geometry.liquidVoid
    assert geometry.solidVolume > 0

    # Header volume and dry/wet mass (kg).
    geometry.headerLiquidVolume = 2 * parameters.headerLength * parameters.depth * geometry.height * parameters.headerVoidFraction
    geometry.headerMass = 4 * parameters.headerThickness * (parameters.headerLength * parameters.depth + parameters.headerLength * geometry.height + parameters.depth * geometry.height) * parameters.solidDensity
    geometry.coreDryMass = geometry.solidVolume * parameters.solidDensity
    geometry.dryMass = geometry.coreDryMass + geometry.headerMass
    geometry.wetMass = geometry.dryMass + (geometry.liquidVoid + geometry.headerLiquidVolume) * parameters.rhoLiquid
    return geometry



def radiator_coefficients(liquid_mass_flow_kg_s, air_mass_flow_kg_s, parameters):
    assert liquid_mass_flow_kg_s > 0 and air_mass_flow_kg_s > 0
    geometry = radiator_geometry(parameters)

    # Mass flux G (kg/(m2 s)) and Re; a: air, l: liquid.
    G_a = air_mass_flow_kg_s / geometry.airFreeArea
    G_l = liquid_mass_flow_kg_s / geometry.liquidFreeArea
    Re_a = G_a * geometry.airDh / parameters.muAir
    Re_l = G_l * geometry.liquidDh / parameters.muLiquid

    # Fin ratios: alpha=s/h, delta=t/l, gamma=t/s.
    alpha = geometry.airClear / parameters.airFinHeight
    delta = parameters.airFinThickness / parameters.airFinLength
    gamma = parameters.airFinThickness / geometry.airClear
    assert 0.134 <= alpha <= 0.997 and 0.012 <= delta <= 0.048 and (0.041 <= gamma <= 0.121)
    assert 120 <= Re_a <= 10000 and Re_l < 2000

    # Air-side Colburn j and Fanning friction factor f.
    j_a = (
        0.6522 * Re_a ** (-0.5403) * alpha ** (-0.1541) * delta ** 0.1499 * gamma ** (-0.0678)
        * (1 + 5.269e-05 * Re_a ** 1.34 * alpha ** 0.504 * delta ** 0.456 * gamma ** (-1.055)) ** 0.1
    )
    f_a = (
        9.6243 * Re_a ** (-0.7422) * alpha ** (-0.1856) * delta ** 0.3053 * gamma ** (-0.2659)
        * (1 + 7.669e-08 * Re_a ** 4.429 * alpha ** 0.92 * delta ** 3.767 * gamma ** 0.236) ** 0.1
    )

    # Air-side Pr and heat-transfer coefficient h (W/(m2 K)).
    Pr_a = parameters.muAir * parameters.cpAir / parameters.kAir
    h_a = j_a * G_a * parameters.cpAir / Pr_a ** (2 / 3)

    # Liquid-channel aspect ratio beta, Nu and Darcy friction factor f_D.
    beta = min(geometry.liquidClear, parameters.liquidFinHeight) / max(geometry.liquidClear, parameters.liquidFinHeight)
    Nu_l = 7.541 * (1 - 2.61 * beta + 4.97 * beta ** 2 - 5.119 * beta ** 3 + 2.702 * beta ** 4 - 0.548 * beta ** 5)
    h_l = Nu_l * parameters.kLiquid / geometry.liquidDh
    f_D_l = 96 / Re_l * (1 - 1.3553 * beta + 1.9467 * beta ** 2 - 1.7012 * beta ** 3 + 0.9564 * beta ** 4 - 0.2537 * beta ** 5)

    # Fin parameter mh and efficiency eta.
    mh_a = math.sqrt(2 * h_a / (parameters.wallConductivity * parameters.airFinThickness)) * parameters.airFinHeight / 2
    mh_l = math.sqrt(2 * h_l / (parameters.wallConductivity * parameters.liquidFinThickness)) * parameters.liquidFinHeight / 2
    eta_a = math.tanh(mh_a) / mh_a
    eta_l = math.tanh(mh_l) / mh_l

    # Effective areas (m2) and overall conductance UA (W/K).
    A_eff_a = geometry.airBaseArea + eta_a * geometry.airFinArea
    A_eff_l = geometry.liquidBaseArea + eta_l * geometry.liquidFinArea
    UA = 1 / (1 / (h_a * A_eff_a) + parameters.wallThickness / (parameters.wallConductivity * geometry.wallArea) + 1 / (h_l * A_eff_l))
    return SimpleNamespace(
        UA=UA,
        airPressureDrop=G_a ** 2 / (2 * parameters.rhoAir) * (parameters.Kair + 4 * f_a * parameters.depth / geometry.airDh),
        liquidPressureDrop=G_l ** 2 / (2 * parameters.rhoLiquid) * (parameters.Kliquid + parameters.headerLossK + f_D_l * parameters.width / geometry.liquidDh),
        ReAir=Re_a,
        ReLiquid=Re_l,
        airFinEfficiency=eta_a,
        liquidFinEfficiency=eta_l,
        geometry=geometry,
    )

def radiator_step(liquid_inlet_temperature_C, air_inlet_temperature_C, liquid_mass_flow_kg_s, air_mass_flow_kg_s, parameters):
    coefficients = radiator_coefficients(liquid_mass_flow_kg_s, air_mass_flow_kg_s, parameters)

    # Heat-capacity rates C (W/K); l: liquid, a: air.
    C_l = liquid_mass_flow_kg_s * parameters.cpLiquid
    C_a = air_mass_flow_kg_s * parameters.cpAir
    C_min = min(C_l, C_a)
    C_r = C_min / max(C_l, C_a)

    # Crossflow, both fluids unmixed: NTU and effectiveness eps.
    NTU = coefficients.UA / C_min
    eps = -math.expm1(NTU ** 0.22 / C_r * math.expm1(-C_r * NTU ** 0.78))

    # Heat Q (W), positive from liquid to air.
    Q = eps * C_min * (liquid_inlet_temperature_C - air_inlet_temperature_C)
    return SimpleNamespace(
        UA=coefficients.UA,
        airPressureDrop=coefficients.airPressureDrop,
        liquidPressureDrop=coefficients.liquidPressureDrop,
        ReAir=coefficients.ReAir,
        ReLiquid=coefficients.ReLiquid,
        airFinEfficiency=coefficients.airFinEfficiency,
        liquidFinEfficiency=coefficients.liquidFinEfficiency,
        geometry=coefficients.geometry,
        heatW=Q,
        liquidOut=liquid_inlet_temperature_C - Q / C_l,
        airOut=air_inlet_temperature_C + Q / C_a,
        effectiveness=eps,
        NTU=NTU,
    )



def air_path(air_mass_flow_kg_s, aircraft_speed_m_s, parameters):
    coefficients = radiator_coefficients(parameters.liquidFlow, air_mass_flow_kg_s, parameters)

    # Core-face air velocity (m/s).
    v_face = air_mass_flow_kg_s / (parameters.rhoAir * parameters.width * parameters.height)
    v_out = air_mass_flow_kg_s / (parameters.rhoAir * parameters.exitArea)

    # Pressure budget dp (Pa): recovered ram, path loss and exit head.
    dp_ram = parameters.inletPressureRecovery * parameters.rhoAir * aircraft_speed_m_s ** 2 / 2
    dp_loss = coefficients.airPressureDrop + parameters.ductLossK * parameters.rhoAir * v_face ** 2 / 2
    dp_exit = parameters.rhoAir * v_out ** 2 / 2
    dp_req = dp_loss + dp_exit

    # Required fan pressure rise (Pa).
    dp_fan = max(0, dp_req - dp_ram)
    return SimpleNamespace(
        ram=dp_ram,
        loss=dp_loss,
        exitHead=dp_exit,
        required=dp_req,
        fan=dp_fan,
        exitVelocity=v_out,
        residual=dp_ram + dp_fan - dp_req,
    )



def air_supply(aircraft_speed_m_s, air_inlet_temperature_C, parameters):

    # Target air mass flow mdot (kg/s) and required pressure.
    mdot_design = parameters.airFlow
    pressure_path = air_path(mdot_design, aircraft_speed_m_s, parameters)
    air_mass_flow_kg_s = mdot_design
    if pressure_path.ram > pressure_path.required * (1 + 1e-10):
        mdot_upper = mdot_design * 1.25
        while air_path(mdot_upper, aircraft_speed_m_s, parameters).required < pressure_path.ram:
            mdot_upper = mdot_upper * 1.25
        air_mass_flow_kg_s = brentq(lambda m: air_path(m, aircraft_speed_m_s, parameters).required - pressure_path.ram, mdot_design, mdot_upper, xtol=1e-14)
    pressure_path = air_path(air_mass_flow_kg_s, aircraft_speed_m_s, parameters)

    # Relative fan speed; zero when ram pressure supplies the flow.
    n_rel = 0.0
    if pressure_path.fan > 1e-08:
        n_rel = math.sqrt(pressure_path.fan / parameters.fanShutoffPressure + (air_mass_flow_kg_s / (parameters.fanFreeFlowRatio * mdot_design)) ** 2)
    assert n_rel <= 1

    # Core-face air velocity (m/s).
    v_face = air_mass_flow_kg_s / (parameters.rhoAir * parameters.width * parameters.height)
    # Prescribed inlet temperature, shared with the AC boundary; no recovery correction.
    T_a_in = air_inlet_temperature_C
    return (air_mass_flow_kg_s, T_a_in, SimpleNamespace(fanSpeedFraction=n_rel, fanPressure=pressure_path.fan))



def coldplate_step(battery_temperature_C, cell_heat_generation_W, total_liquid_mass_flow_kg_s, segment_inlet_temperature_C, parameters):
    coldplate = parameters.coldplate

    # Segment heat capacity C_b (J/K) and channel capacity rate C_l (W/K).
    N = coldplate.numSegments
    n_cell = coldplate.transverseCells / coldplate.numParallelChannels
    C_b = coldplate.cellMass * n_cell * coldplate.cellSpecificHeat
    C_l = total_liquid_mass_flow_kg_s / coldplate.numParallelChannels * coldplate.coolantSpecificHeat

    # Coldplate Nu, D_h (m), U (W/(m2 K)) and UA (W/K).
    Nu = liquid_nusselt_number_rect_channel(coldplate.channelWidth, coldplate.channelHeight)
    D_h = 2 * coldplate.channelWidth * coldplate.channelHeight / (coldplate.channelWidth + coldplate.channelHeight)
    U = 1 / (D_h / (Nu * coldplate.coolantConductivity) + coldplate.plateThickness / coldplate.plateConductivity)
    UA = U * (coldplate.channelWidth + 2 * coldplate.channelHeight) * coldplate.channelLength / N

    # Effective conductance K_eff (W/K) after eliminating fluid mean temperature.
    K_eff = 1 / (1 / UA + 1 / (2 * C_l))
    assert K_eff / C_l <= 1

    # March downstream: battery T_b and coolant T_l temperatures (degC).
    T_b_next = np.zeros(N)
    T_l_out = np.zeros(N)
    for i in range(N):
        T_b_next[i] = (C_b * battery_temperature_C[i] + cell_heat_generation_W * n_cell + K_eff * segment_inlet_temperature_C) / (C_b + K_eff)
        T_l_out[i] = segment_inlet_temperature_C + K_eff / C_l * (T_b_next[i] - segment_inlet_temperature_C)
        segment_inlet_temperature_C = T_l_out[i]
    return (T_b_next, T_l_out)

def coldplate_axial_step(
    battery_temperature_C,
    cell_heat_generation_W,
    total_liquid_mass_flow_kg_s,
    segment_inlet_temperature_C,
    parameters,
    *,
    segment_conductance_W_K=None,
):
    """Advance axial cell temperatures and return outlet temperatures along the coolant path.

    Pass segment_conductance_W_K for a single serial channel with a segment-to-cell
    map in parameters.coldplate.segmentCellIndices. Each conductance includes the
    wall and liquid-side resistances. Mapped cells contact the plate directly.
    """
    if segment_conductance_W_K is not None:
        return _coldplate_mapped_axial_step(
            battery_temperature_C,
            cell_heat_generation_W,
            total_liquid_mass_flow_kg_s,
            segment_inlet_temperature_C,
            parameters,
            segment_conductance_W_K,
        )

    coldplate = parameters.coldplate

    # Axial node heat capacity C_b (J/K) and channel capacity rate C_l (W/K).
    N = coldplate.numSegments
    M = battery_temperature_C.shape[0]
    n_cell = coldplate.transverseCells / coldplate.numParallelChannels
    C_b = coldplate.cellMass * n_cell * coldplate.cellSpecificHeat / M
    C_l = total_liquid_mass_flow_kg_s / coldplate.numParallelChannels * coldplate.coolantSpecificHeat
    Q_b = cell_heat_generation_W * n_cell / M
    assert M >= 2 and battery_temperature_C.shape == (M, N)

    # Coldplate Nu, D_h (m), U (W/(m2 K)) and UA (W/K).
    Nu = liquid_nusselt_number_rect_channel(coldplate.channelWidth, coldplate.channelHeight)
    D_h = 2 * coldplate.channelWidth * coldplate.channelHeight / (coldplate.channelWidth + coldplate.channelHeight)
    U = 1 / (D_h / (Nu * coldplate.coolantConductivity) + coldplate.plateThickness / coldplate.plateConductivity)
    UA = U * (coldplate.channelWidth + 2 * coldplate.channelHeight) * coldplate.channelLength / N

    # Battery cross-sectional area A_b (m2) and axial conductance G_z (W/K).
    A_b = np.pi * coldplate.cellDiameter**2 / 4 * n_cell
    dz = coldplate.cellHeight / M
    G_z = coldplate.cellAxialConductivity * A_b / dz

    # Bottom half-node resistance R_b (K/W) and TIM resistance R_tim (K/W).
    R_b = dz / (2 * coldplate.cellAxialConductivity * A_b)
    R_tim = coldplate.timThickness / (coldplate.timConductivity * A_b)

    # Effective conductance K_eff (W/K) after eliminating fluid mean temperature.
    K_eff = 1 / (R_b + R_tim + 1 / UA + 1 / (2 * C_l))
    assert K_eff / C_l <= 1

    # Axial energy balance coefficients (W/K) and source terms (W).
    S = C_b / parameters.timeStep
    d = np.full(M, S + 2 * G_z)
    d[0] = S + G_z + K_eff
    d[-1] = S + G_z
    b = S * battery_temperature_C + Q_b

    # Eliminate axial temperatures from the insulated top to the cooled bottom.
    for j in range(M - 1, 0, -1):
        f = G_z / d[j]
        d[j - 1] -= f * G_z
        b[j - 1] += f * b[j]

    # March downstream: battery bottom node T_b and coolant T_l temperatures (degC).
    T_b_next = np.zeros((M, N))
    T_l_out = np.zeros(N)
    for i in range(N):
        T_b_next[0, i] = (b[0, i] + K_eff * segment_inlet_temperature_C) / d[0]
        T_l_out[i] = segment_inlet_temperature_C + K_eff / C_l * (T_b_next[0, i] - segment_inlet_temperature_C)
        segment_inlet_temperature_C = T_l_out[i]

    # Recover axial node temperatures from the cooled bottom to the insulated top.
    for j in range(1, M):
        T_b_next[j] = (b[j] + G_z * T_b_next[j - 1]) / d[j]

    return (T_b_next, T_l_out)


def _coldplate_mapped_axial_step(
    battery_temperature_C,
    cell_heat_generation_W,
    liquid_mass_flow_kg_s,
    inlet_temperature_C,
    parameters,
    segment_conductance_W_K,
):
    coldplate = parameters.coldplate
    T_b = np.asarray(battery_temperature_C, dtype=float)
    M, N_cells = T_b.shape
    segment_cell = np.asarray(coldplate.segmentCellIndices)
    UA = np.asarray(segment_conductance_W_K, dtype=float)
    if (segment_cell.ndim != 1 or not np.issubdtype(segment_cell.dtype, np.integer)
            or not np.array_equal(np.unique(segment_cell), np.arange(N_cells))):
        raise ValueError("Each coolant segment must map to one valid cell, and every cell must be mapped.")
    if UA.shape != segment_cell.shape or not np.all(np.isfinite(UA) & (UA > 0)):
        raise ValueError("Supply one finite, positive conductance per coolant segment.")

    # Node heat capacity per time step S and coolant capacity rate C_l, both in W/K.
    S = coldplate.cellMass * coldplate.cellSpecificHeat / (M * parameters.timeStep)
    C_l = liquid_mass_flow_kg_s * coldplate.coolantSpecificHeat
    if not np.isfinite(C_l) or C_l <= 0:
        raise ValueError("The inlet coolant capacity rate must be finite and positive.")

    # Axial conduction with an insulated top face and a basal heat flow.
    dz = coldplate.cellHeight / M
    A_b = np.pi * coldplate.cellDiameter**2 / 4
    G_z = coldplate.cellAxialConductivity * A_b / dz
    R_half = 0.5 / G_z
    D = np.diff(np.eye(M), axis=0)
    A_z = S * np.eye(M) + G_z * (D.T @ D)
    response = np.linalg.solve(A_z, np.eye(M)[:, 0])
    T_free = np.linalg.solve(A_z, S * T_b + cell_heat_generation_W / M)

    # Sum heat from segments under the same cell through one bottom half-node resistance.
    P = np.eye(N_cells)[:, segment_cell]
    R_face = (response[0] + R_half) * (P.T @ P)
    # Segment inlet temperature includes all upstream heat flows in the serial channel.
    N_seg = segment_cell.size
    R_flow = np.tril(np.ones((N_seg, N_seg)), k=-1) / C_l
    Q_seg = np.linalg.solve(
        R_face + R_flow + np.diag(1.0 / UA),
        T_free[0, segment_cell] - inlet_temperature_C,
    )
    T_b_next = T_free - response[:, None] * (P @ Q_seg)
    T_l_out = inlet_temperature_C + np.cumsum(Q_seg) / C_l
    return T_b_next, T_l_out


class LiquidAirRadiator:
    """Stateless liquid-air component with attribute-style parameters and results."""
    def __init__(self, parameters):
        self.parameters = parameters

    def evaluate(self, liquid_inlet_temperature_C: float, air_inlet_temperature_C: float,
                 liquid_mass_flow_kg_s: float, air_mass_flow_kg_s: float):
        return radiator_step(liquid_inlet_temperature_C, air_inlet_temperature_C,
                             liquid_mass_flow_kg_s, air_mass_flow_kg_s, self.parameters)


# =============================================================================
# Air-cooled PCM thermal model
# =============================================================================


def pcm_effective_cp(T_pcm, cp_pcm, L_pcm, T_melt_start, T_melt_end):
    """Return CE apparent specific heat in J/(kg K); temperatures are in degC."""
    T_pcm = np.asarray(T_pcm, dtype=float)
    cp_pcm_phase_change = cp_pcm + L_pcm / (T_melt_end - T_melt_start)
    return np.where(
        (T_pcm >= T_melt_start) & (T_pcm <= T_melt_end),
        cp_pcm_phase_change,
        cp_pcm,
    )

def cal_pcm_energy_balance(T_dist, args):
    """Calculate one-step energy transfers and storage changes in J.

    State order: [T_cool[0:N], T_pcm[0:N], T_bat[0:N]]. Temperatures: degC.
    One battery node, one PCM node and one air segment represent each position.
    Air heating is quasi-steady advection; battery and PCM storage are transient.

    Required thermal inputs:
      dt [s], T_bat_pre, T_pcm_pre, m_bat and m_pcm [kg per cell],
      cp_bat and cp_pcm [J/(kg K)], L_pcm [J/kg],
      T_melt_start, T_melt_end [degC], R_bat_pcm [K/W per cell].
    num_cell_seg is the number of equivalent parallel cells per segment.
    Active air cooling additionally uses T_cool_in [degC], u_cool_in [m/s],
      A_cool_cs [m2], rho_cool [kg/m3], cp_cool [J/(kg K)],
      htc_cool [W/(m2 K)] and A_HT_seg [m2, TOTAL exposed PCM area per segment].
    Scalar or length-N segment properties are accepted through broadcasting.
    PCM material parameters and the phase-change interval describe one material.

    Heat path: battery -> R_bat_pcm -> PCM node -> external air convection.
    No cold plate, aluminum shell, direct battery-air path, axial PCM conduction,
    or internal melt flow is included. R_bat_pcm is supplied by the case model.
    is_cool=False disables heat removal but retains battery-PCM exchange.
    """
    T_cool, T_pcm, T_bat = np.split(np.asarray(T_dist, dtype=float), 3)
    dt = args['dt']
    num_cell_seg = np.asarray(args.get('num_cell_seg', 1.0), dtype=float)

    # Convert per-cell masses and thermal resistance to segment quantities.
    m_bat_seg = np.asarray(args['m_bat'], dtype=float) * num_cell_seg
    m_pcm_seg = np.asarray(args['m_pcm'], dtype=float) * num_cell_seg
    R_bat_pcm_seg = np.asarray(args['R_bat_pcm'], dtype=float) / num_cell_seg

    Qdot_bat_pcm = (T_bat - T_pcm) / R_bat_pcm_seg
    Qdot_pcm_air = np.zeros_like(T_pcm)
    Qdot_air_advection = np.zeros_like(T_cool)

    if args.get('is_cool', True):
        T_air_upstream = np.concatenate(([args['T_cool_in']], T_cool[:-1]))
        if args.get('upwind_scheme', False):
            T_air_exchange = T_air_upstream
        else:
            T_air_exchange = 0.5 * (T_air_upstream + T_cool)

        # Convection acts on the exposed outer PCM surface.
        htc_cool = np.asarray(args['htc_cool'], dtype=float)
        A_pcm_air_seg = np.asarray(args['A_HT_seg'], dtype=float)
        Qdot_pcm_air = htc_cool * A_pcm_air_seg * (T_pcm - T_air_exchange)

        # Use the actual inlet velocity for mass flow, not the local gap velocity.
        m_dot_air = args['rho_cool'] * args['u_cool_in'] * args['A_cool_cs']
        Qdot_air_advection = m_dot_air * args['cp_cool'] * (T_cool - T_air_upstream)

    # Integrate the rectangular apparent heat capacity over this temperature step.
    T_pcm_pre = np.asarray(args['T_pcm_pre'], dtype=float)
    T_start = args['T_melt_start']
    width = args['T_melt_end'] - T_start
    phase_change_dT = (
        np.clip(T_pcm - T_start, 0.0, width)
        - np.clip(T_pcm_pre - T_start, 0.0, width)
    )
    Q_pcm = m_pcm_seg * (
        args['cp_pcm'] * (T_pcm - T_pcm_pre)
        + args['L_pcm'] / width * phase_change_dT
    )
    Q_bat = m_bat_seg * args['cp_bat'] * (
        T_bat - np.asarray(args['T_bat_pre'], dtype=float)
    )

    return (
        Qdot_bat_pcm * dt,
        Qdot_pcm_air * dt,
        Qdot_air_advection * dt,
        Q_pcm,
        Q_bat,
    )


def cal_pcm_power_residual(T_dist, args):
    """Return raw battery, PCM and air balance residuals in W.

    Q_gen is heat generation in W PER CELL (scalar or length-N array).
    least_squares performs the residual squaring internally.
    """
    Q_bat_pcm, Q_pcm_air, Q_air_advection, Q_pcm, Q_bat = (
        cal_pcm_energy_balance(T_dist, args)
    )
    Q_gen = (
        np.asarray(args['Q_gen'], dtype=float)
        * np.asarray(args.get('num_cell_seg', 1.0), dtype=float)
        * args['dt']
    )

    res_bat = Q_gen - Q_bat - Q_bat_pcm
    res_pcm = Q_bat_pcm - Q_pcm - Q_pcm_air
    res_air = Q_pcm_air - Q_air_advection

    return np.concatenate((res_bat, res_pcm, res_air)) / args['dt']


def solve_coolant_pcm_temperature_distribution(args, tol=1e-6, maxiter=1000, debug=False):

    T_bat_pre = args.get("T_bat_pre")
    T_pcm_pre = args.get("T_pcm_pre")
    num_seg = len(T_bat_pre)
    T_cool_in = args.get("T_cool_in")
    is_cool = args.get("is_cool")
    args["debug"] = debug

    T_cool_out = args.get("T_cool_out")
    T_cool_pre = args.get("T_cool_pre")

    # Use previous time-step coolant temperature as the initial guess.
    # If it is unavailable or invalid, fall back to the original linear guess.
    if not is_cool:
        T_cool = np.ones(num_seg) * T_cool_in
    elif T_cool_pre is not None and np.all(np.isfinite(T_cool_pre)):
        T_cool = copy.deepcopy(T_cool_pre)
    else:
        T_cool = np.linspace(T_cool_in, T_cool_out, num_seg + 1)[1:]

    # Keep the initial guess within the lower bound.
    if is_cool:
        T_cool = np.maximum(T_cool, T_cool_in + 1e-8)

    # Use previous PCM and battery temperatures as the initial guess.
    T_pcm = copy.deepcopy(T_pcm_pre)
    T_bat = copy.deepcopy(T_bat_pre)

    T_dist = np.concatenate((T_cool, T_pcm, T_bat))

    if debug:
        print(f"Initial guess for {len(T_cool)} coolant temperatures along the flow path: {T_cool}")
        print(f"Initial guess for {len(T_pcm)} PCM temperatures along the flow path: {T_pcm}")
        print(f"Initial guess for {len(T_bat)} battery temperatures along the flow path: {T_bat}")

    num_solutions = len(T_dist)

    upper_bound = np.ones(num_solutions) * (T_cool_in + 300)
    lower_bound = np.ones(num_solutions) * T_cool_in

    res = opt.least_squares(
        cal_pcm_power_residual,
        T_dist,
        args=([args]),
        method='trf',
        verbose=2 if debug else 0,
        ftol=tol,
        max_nfev=maxiter,
        bounds=(lower_bound, upper_bound)
    )

    # output the battery, PCM and coolant temperature distribution for debugging
    if debug:
        print("Optimization success:", res.success)
        print("Final residual:", res.fun)
        print("Optimized coolant, PCM and battery temperatures:", res.x)

    return res.x
