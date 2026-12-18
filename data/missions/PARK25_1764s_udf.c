#include "udf.h"
#include "math.h"


#define CAPACITY_AH         3.0
#define SOC_INIT            1.0
#define CTH                 2000.0   


#define ALPHA               2.6e-3
#define BETA               -5.0e-1


#define PI_VAL              3.14159265358979323846
#define BATTERY_DIAMETER    0.018   
#define BATTERY_HEIGHT      0.065    
#define BATTERY_VOLUME     (PI_VAL*0.25*BATTERY_DIAMETER*BATTERY_DIAMETER*BATTERY_HEIGHT)


#define UDM_VTH             0


typedef struct
{
	real t_start;
	real t_end;
	real crate;
} CrateSegment;

static CrateSegment g_crate_schedule[] =
{
	{0.0, 12.0, 3.62387930656084},
	{12.0, 42.0, 2.97644294916345},
	{42.0, 182.0, 1.47512557146722},
	{182.0, 1402.0, 1.10610916374628},
	{1402.0, 1542.0, 0.40510175414200},
	{1542.0, 1572.0, 1.98896585467436},
	{1572.0, 1752.0, 4.14325726713348},
	{1752.0, 1764.0, 4.13475389314019},
	{1764.0, 1.0e20, 0.0}
};


static int get_num_segments(void)
{
	return (int)(sizeof(g_crate_schedule) / sizeof(g_crate_schedule[0]));
}

static real lerp(real x, real x1, real x2, real y1, real y2)
{
	if (fabs(x2 - x1) < 1.0e-20)
		return y1;
	return y1 + (x - x1) * (y2 - y1) / (x2 - x1);
}

static real get_crate_at_time(real time_s)
{
	int i, nseg;

	nseg = get_num_segments();

	for (i = 0; i < nseg; ++i)
	{
		if (time_s >= g_crate_schedule[i].t_start &&
			time_s < g_crate_schedule[i].t_end)
		{
			return g_crate_schedule[i].crate;
		}
	}

	return g_crate_schedule[nseg - 1].crate;
}


static real get_soc_from_time(real time_s)
{
	int i, nseg;
	real discharged_equiv_time_s;
	real dt_seg;
	real soc;

	nseg = get_num_segments();
	discharged_equiv_time_s = 0.0;

	for (i = 0; i < nseg; ++i)
	{
		real t1, t2, crate;

		t1 = g_crate_schedule[i].t_start;
		t2 = g_crate_schedule[i].t_end;
		crate = g_crate_schedule[i].crate;

		if (time_s <= t1)
			break;

		if (time_s >= t2)
			dt_seg = t2 - t1;
		else
			dt_seg = time_s - t1;

		if (dt_seg < 0.0)
			dt_seg = 0.0;

		discharged_equiv_time_s += crate * dt_seg;
	}

	soc = SOC_INIT - discharged_equiv_time_s / 3600.0;
	return soc;
}

static real get_current_from_time(real time_s)
{
	real crate_now;
	crate_now = get_crate_at_time(time_s);
	return crate_now * CAPACITY_AH;
}


static real update_vth_stepwise(real vth_old, real dt, real Iout, real RThc)
{
	real tau, decay;

	tau = RThc * CTH;

	if (dt <= 0.0)
		return vth_old;

	if (tau <= 1.0e-20)
		return Iout * RThc;

	decay = exp(-dt / tau);

	return vth_old * decay + Iout * RThc * (1.0 - decay);
}



static real voc_30Q(real soc)
{
	return 3.43 * exp(0.1938 * soc) - 0.5517 * exp(-5.0321 * soc);
}


static real dvoc_dT_30Q(real soc)
{
	real s = soc;
	real s2 = s * s;
	real s3 = s2 * s;
	real s4 = s3 * s;
	real s5 = s4 * s;
	real s6 = s5 * s;

	return 1.0e-3 * (
		-36.827 * s6
		+ 109.94  * s5
		- 119.77  * s4
		+ 58.206  * s3
		- 13.498  * s2
		+ 2.4143  * s
		- 0.3405
		);
}


static real r0_20C(real soc)
{
	return 0.0697 * exp(-12.4547 * soc) + 0.0219 * exp(0.1674 * soc);
}

static real r0_30C(real soc)
{
	return 0.0470 * exp(-17.2961 * soc) + 0.0222 * exp(0.1087 * soc);
}

static real r0_45C(real soc)
{
	return 0.0446 * exp(-17.4001 * soc) + 0.0219 * exp(0.0766 * soc);
}

static real r0_60C(real soc)
{
	return 0.0448 * exp(-18.6274 * soc) + 0.0225 * exp(0.1070 * soc);
}


static real rth_20C(real soc)
{
	return -0.0356 * soc + 0.0592;
}

static real rth_30C(real soc)
{
	return -0.0306 * soc + 0.0485;
}

static real rth_45C(real soc)
{
	return -0.0260 * soc + 0.0451;
}

static real rth_60C(real soc)
{
	return -0.0296 * soc + 0.0447;
}


static void interp_corrected_r0_rth(real Tb_C, real soc, real crate_now,
	real *R0c, real *RThc)
{
	real R0_base, RTh_base;
	real r0a, r0b, rtha, rthb;

	if (crate_now < 1.0e-12)
		crate_now = 1.0e-12;

	if (Tb_C <= 20.0)
	{
		R0_base = r0_20C(soc);
		RTh_base = rth_20C(soc);
	}
	else if (Tb_C < 30.0)
	{
		r0a = r0_20C(soc);
		r0b = r0_30C(soc);
		rtha = rth_20C(soc);
		rthb = rth_30C(soc);

		R0_base = lerp(Tb_C, 20.0, 30.0, r0a, r0b);
		RTh_base = lerp(Tb_C, 20.0, 30.0, rtha, rthb);
	}
	else if (Tb_C < 45.0)
	{
		r0a = r0_30C(soc);
		r0b = r0_45C(soc);
		rtha = rth_30C(soc);
		rthb = rth_45C(soc);

		R0_base = lerp(Tb_C, 30.0, 45.0, r0a, r0b);
		RTh_base = lerp(Tb_C, 30.0, 45.0, rtha, rthb);
	}
	else if (Tb_C < 60.0)
	{
		r0a = r0_45C(soc);
		r0b = r0_60C(soc);
		rtha = rth_45C(soc);
		rthb = rth_60C(soc);

		R0_base = lerp(Tb_C, 45.0, 60.0, r0a, r0b);
		RTh_base = lerp(Tb_C, 45.0, 60.0, rtha, rthb);
	}
	else
	{
		R0_base = r0_60C(soc);
		RTh_base = rth_60C(soc);
	}

	*R0c = R0_base + ALPHA / crate_now;
	*RThc = RTh_base * exp(BETA * crate_now);
}


DEFINE_INIT(init_battery_vth, domain)
{
	Thread *t;
	cell_t c;

	thread_loop_c(t, domain)
	{
		begin_c_loop(c, t)
		{
			C_UDMI(c, t, UDM_VTH) = 0.0;
		}
		end_c_loop(c, t)
	}
}


DEFINE_SOURCE(battery_heat_source, c, t, dS, eqn)
{
	real time_s;
	real Tb_K, Tb_C;
	real soc;
	real crate_now;
	real Iout;
	real Voc, dVocdT;
	real R0c, RThc;
	real VTh, Vout;
	real Qjoule, Qentropy, Qheat;
	real qvol;

	time_s = CURRENT_TIME;
	Tb_K = C_T(c, t);
	Tb_C = Tb_K - 273.15;

	crate_now = get_crate_at_time(time_s);
	Iout = get_current_from_time(time_s);
	soc = get_soc_from_time(time_s);

	Voc = voc_30Q(soc);
	dVocdT = dvoc_dT_30Q(soc);

	interp_corrected_r0_rth(Tb_C, soc, crate_now, &R0c, &RThc);

	VTh = C_UDMI(c, t, UDM_VTH);

	Vout = Voc - VTh - Iout * R0c;

	Qjoule = Iout * (Voc - Vout);
	Qentropy = -Iout * Tb_K * dVocdT;
	Qheat = Qjoule + Qentropy;

	qvol = Qheat / BATTERY_VOLUME;

	dS[eqn] = 0.0;
	return qvol;
}


DEFINE_EXECUTE_AT_END(update_battery_vth)
{
	Domain *domain;
	Thread *t;
	cell_t c;
	real time_s, dt;

	domain = Get_Domain(1);
	time_s = CURRENT_TIME;
	dt = RP_Get_Real("physical-time-step");

	thread_loop_c(t, domain)
	{
		begin_c_loop(c, t)
		{
			real Tb_K, Tb_C;
			real soc;
			real crate_now;
			real Iout;
			real R0c, RThc;
			real vth_old, vth_new;

			Tb_K = C_T(c, t);
			Tb_C = Tb_K - 273.15;

			crate_now = get_crate_at_time(time_s);
			Iout = get_current_from_time(time_s);
			soc = get_soc_from_time(time_s);

			interp_corrected_r0_rth(Tb_C, soc, crate_now, &R0c, &RThc);

			vth_old = C_UDMI(c, t, UDM_VTH);
			vth_new = update_vth_stepwise(vth_old, dt, Iout, RThc);

			C_UDMI(c, t, UDM_VTH) = vth_new;
		}
		end_c_loop(c, t)
	}
}