"""Fixed-step opt-in, compiled against SHA-256-pinned native fragments (no history).

120 Hz: step=0.00833333377, catch-up=16, sub-rate=0.25, every-tick delay=6.
Good exit=0; pass-through provider control exit=1 (native step=0.0166666675).
Intro wait: 120 Hz advances 1 count / 2 calls (0.5/call); unset advances
2 counts / 2 calls (1/call). Intro-only pass-through control exits 1 at 2
instead of 1; good exits 0. Unset intro guest/Cpu byte differences=0.
Unset: all guest bytes and Cpu state match the originals, including stack scratch.
Drift points (006BE570), one second at 22 m/s (3.904 points per 1/60 s): native
60 Hz awards 180; 120 Hz with the carry 180; drift-pass-through control 120, exit 1.
Busted meter (00449820, think task 15 Hz): fill 0-5 / drain 3-0 native 60 Hz 5.0000 /
1.5167 s; 120 Hz wrapped 5.0000 / 1.5083 s (one 1/120 s step); busted-pass-through
control 2.5000 / 0.7583 s (0.5x), exit 1. Bar: 1 % or one step, whichever is larger.
Cadence (whole multiples of 60 Hz; chassis 00703A70 and engine 006FFE60 as counting
stand-ins on the native body step 006F64A0 + 006E8B40's linear step + 006E8870):
height after 2/60 s on 20 kN, native 60 Hz 2.5754 mm, 120 Hz wrapped 2.5754 (2 chassis
calls of 1/60 s), cadence-pass-through control 2.1461 (4 calls), exit 1; free fall
-8.1773 / -8.1773 / plain -6.8144 mm. Bar 1e-4 relative. Inside a slot a sleeping body
and a body in its no-gravity state get no force; cadence-gravity-always control wakes
the sleeping body, exit 1. 30/60 Hz and unset: both providers pass through.
Simple AI cadence: the skipped 120 Hz sample and the current sample reach both
consumers. Steering is 0.1875 vs 0.25 with sampling disabled (exit 1).
The three native input getters see the same means. Local-player and unset
guest differences=0.
Burnout start (006EF990) and tire update (006EE920 006EF1FE-006EF2B3 + 006DF6D0) are
scaled only off the cadence; checked at 30 Hz: the 60 Hz breakaway slip 17.97581 m/s
-> count 5, k 0.5087; 30 Hz plain count 6 k 0.4643, wrapped 5 / 0.5087,
burnout-pass-through control exit 1 (bar: count equal, k 1 %). Tire over 1/30 s:
torque 1000 from rest, native 60 Hz 750.0, 30 Hz wrapped 750.0, plain 500.0; slip
removal at traction 0.5 from 10 rad/s 5.6250 / 5.6250 / plain 7.5000;
tire-pass-through control exit 1. Bar 1e-4 relative. At 120 and 480 Hz both pass through.
Also covers 30/60/480 Hz, callback dt/mode/slow motion, task delay ownership,
accumulator carry, inactive simulation, slot policy at Off/120/60/40 and recovery.
A held diagnostic shot posts 0 lockstep ticks. The original batch path posts
1 tick and fails the control. Releasing the held shot resumes with 1 tick.
Exit 3 without private outputs. Dependencies: carbon_simrate.c,
carbon_picture_clock.c, game_picture_present.h, features/picture_09.json,
hooks/picture_09.json, runtime/looppace.h and runtime/overlay.m.
"""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PRIVATE = HERE / 'private_runtime'
FRAGMENTS = {
    '00761150': '51d9cbd9fd87dc68c8b87d799f3c8ced3a20ddb7a9aefab29a624b5738998eb1',
    '00764980': '85b286c44818228c6de6bb9b37d921185208b42631afdd00a86ac71b673a42dc',
    '0076ACE0': '1bc3e9d02d3c6cf8346a2a20d19eb4075bc7849573e6137274c7956290426ab0',
    '00760C70': '3af2fc6cf4b801f9a5bd7d5b40e7d83d7331948672f414ba0bce1796c0c05234',
    '0087EAC0': '613c584ed1cb82b7014a6eca36763dae6aec8f78e3feb2d21d5d02ee0a30312c',
    '00769A20': '5f456e30a83c3c9b8f8c3a13bd72886a112e23327545a7053611226b52ae0e0c',
    '006EF990': 'a7f3d544175b47ed40ffbbfbcc7ff9fa4d1a57ea18813d882f2d93671adbd18b',
    '00481AE0': '00c6bca4975ee56955f34a321caba15d428093778991140216bbd7d33bb7cd67',
    '006A1C90': '7b77d4ba653d2d23cb0b725bf0d7e7d56c8845c1b7d8c965547f58f1ef6d6d24',
    '006DF6D0': '40fd13a319578c472a0ef2ed97355453c22a40f5cb854bcde7abeeb00601e070',
    '006F64A0': 'e3627b4d73bdd1d9799eb9bc9217e4cf3e94625bc22df2c18ffdb192fa6cc9d3',
    '006E8870': '9ae0a0ec77a196422564e3be33f6b6c43248f11e2e87063218cf7ca4fbedd456',
    '006E82B0': '4b1dd65b441a8a47072dceaf773d7ff5d18a011a14b6f5f76bc0e32ffc1d537c',
    '0043BCE0': '893b77692b6edb3458c857615df553ba076dd5c7c6460eb13f2a84f89d53d109',
    '0043BD00': 'f93d836e848755ed693bdc876aa674a29b90b3275c3939a09c25ebd42f563f5d',
    '0043BCF0': '3824883863b1059e12112a405f19397abd1f2f6c03a5889ba1fb1d37164d3bc9',
}
CALLEES = {'0087EAC0', '00481AE0', '006A1C90', '006F64A0', '006E8870', '006E82B0',
           '0043BCE0', '0043BD00', '0043BCF0'}
# 006E8B40's linear step (006E8B8A-006E8BFF): v += dt F / m, torque x dt, x += dt v.
BODY_STEP = ('    /* 006E8B8A:', '    /* 006E8BFF:',
             '149e3361a62c7ab2ae22e27364d54d1868e107e106b4df4ab193292c0bc28139')
# Burnout start constants and BurnoutFrictionTable (graph 00A63A88 and its 6 points).
BURNOUT = (0x9C2888, 0x9E5954, 0x9E4F2C, 0xA637F8, 0xA63800, 0xA637FC, 0xA63A88, 0xA63A8C)
# The native add of 006BE570 (006BECF9-006BED5B): product, ftol, points, combo clock.
DRIFT_ADD = ('    /* 006BECF9: fld dword ptr [0x9e29c4] */', '    /* 006BED5E:',
             'ab714b5ded7e4208e9df3c52c2b594545824ba57bcd6b4c6ce9d512cbd75a762')
# 00449820's busted meter: the rate-1 task's add and clamp (00449836-00449870) and the
# quarter-rate task's cached fill/drain share (0044A2A9-0044A2F2).
BUSTED_ADD = ('    /* 00449836:', '    /* 00449876:',
              '9f3cc2f8aafb014677ce9c9a50b4278073d7260add1e4e1f835d290d4df2f8f2')
# 006EE920's sliding-tire torque average, slip removal and wheel-speed step
# (006EF1FE-006EF2B3), ending in its 006DF6D0 call.
TIRE_STEP = ('    /* 006EF1FE:', '    /* 006EF2B8:',
             '1066f487f0a013c992a9009fbde17a9b36a8f177be53cc1a5964f51b6ce2c138')
BUSTED_CACHE = ('    /* 0044A2A9:', '    /* 0044A2F4:',
                '54fdbd0cd898d6514827ceeff25d358793c67181db5eec9914f69b4929d611f8')


def drift_add(pin=DRIFT_ADD):
    for path in (HERE / 'out/carbon-base').glob('NFSC_*.c'):
        source = path.read_text()
        if pin[0] in source:
            start = source.index(pin[0])
            fragment = source[start:source.index(pin[1], start)]
            assert hashlib.sha256(fragment.encode()).hexdigest() == pin[2]
            return fragment
    raise AssertionError('missing fragment ' + pin[0])


def original(address):
    for path in (HERE / 'out/carbon-base').glob('NFSC_*.c'):
        source = path.read_text()
        match = re.search(r'void (?:f_|carbon_orig_)' + address + r'\(Cpu [^)]*\)\s*\{', source)
        if match:
            fragment = source[match.start():source.index('\n}', match.end()) + 2]
            fragment = re.sub(r'void (?:f_|carbon_orig_)' + address,
                              'void native_' + address, fragment, count=1)
            assert hashlib.sha256(fragment.encode()).hexdigest() == FRAGMENTS[address], address
            return fragment
    raise AssertionError('missing original ' + address)


HARNESS = r'''
#include "host.h"
#include "looppace.h"
#include <math.h>
#include <stdarg.h>
#include <stdlib.h>
/* Include the native busted-meter global at 01083BFC in the guest fixture. */
enum { GUEST_BYTES = 0x1090000 };
uint8_t *G;
#define CHECK(x) do { if(!(x)) { fprintf(stderr,"SIMRATE CHECK %d: %s\n",__LINE__,#x); exit(1); } } while(0)
static const uint32_t self=0x100000;
static uint32_t posted, batches, callback_mode=3;
static float callback_dt, callback_speed=1;
static int callbacks=1, cleanups, mode_updates;
static int intro_syncs, intro_loads, intro_starts;
int user32_display_hz(void) { return 120; }
void f_0087EAC0(Cpu *c);
void native_0087EAC0(Cpu *c);
void f_0087EAC0(Cpu *c) { native_0087EAC0(c); }
void native_00481AE0(Cpu *c);
void f_00481AE0(Cpu *c) { native_00481AE0(c); }
void native_006A1C90(Cpu *c);
void f_006A1C90(Cpu *c) { native_006A1C90(c); }
static float drift_speed;
static int drift_scores;
static char drift_line[256];
void diag_event(const char *f,...) { va_list a;va_start(a,f);vsnprintf(drift_line,sizeof drift_line,f,a);va_end(a); }
void f_00561590(Cpu *c) { CHECK(M32(c->esp+4)==0x1c);c->eax=0x200000;c->esp+=4; }
void f_00672C70(Cpu *c) { CHECK(c->ecx==0x200000);posted=M32(c->esp+8);++batches;c->esp+=24; }
void f_0060DC60(Cpu *c) { c->esp+=8; }
void f_00465930(Cpu *c) { c->eax=0;c->esp+=4; }
void f_00461340(Cpu *c) { c->esp+=12; }
void f_00463A80(Cpu *c) { (void)c;abort(); }
void f_00678410(Cpu *c) { (void)c;abort(); }
void f_0075C4B0(Cpu *c) { c->eax=0;c->esp+=4; }
void f_00761010(Cpu *c) { c->eax=0x300000;c->esp+=24; }
void f_0075CA40(Cpu *c) { c->eax=c->ecx;c->esp+=4; }
void f_0076AC90(Cpu *c) { ++cleanups;c->esp+=4; }
void f_0060CB50(Cpu *c) {
    CHECK(c->ecx==0x330000);
    uint32_t key=M32(c->esp+4);CHECK(key==0x75c250||key==0x66b500);
    c->eax=callbacks?(key==0x75c250?0x340000:0x340100):0;c->esp+=8;
}
void f_00764BC0(Cpu *c) { CHECK(c->ecx==self && M32(c->esp+4)==7);++mode_updates;c->esp+=8; }
void f_00763590(Cpu *c) { CHECK(c->ecx==self-4);++intro_syncs;c->esp+=8; }
void f_00763300(Cpu *c) { c->esp+=8; }
void f_007697A0(Cpu *c) { CHECK(c->ecx==self-4);M32(self+0x31c)=5;++intro_starts;c->esp+=4; }
void f_0045E690(Cpu *c) { CHECK(c->ecx==0x410000);++intro_loads;c->esp+=8; }
void f_0066E1A0(Cpu *c) { (void)c;abort(); }
void f_00670FA0(Cpu *c) { (void)c;abort(); }
void dispatch(Cpu *c,uint32_t fn) {
    if(fn==0x350000) {
        CHECK(c->ecx==0x340000);callback_dt=MF32(c->esp+4);
        CHECK(MF32(c->esp+8)==MF32(self+0x1c));x87_push(c,callback_speed);c->esp+=12;
    } else if(fn==0x350100) {
        CHECK(c->ecx==0x340100);c->eax=callback_mode;c->esp+=8;
    } else if(fn==0x350104) {
        CHECK(c->ecx==0x340100);c->eax=7;c->esp+=4;
    } else if(fn==0x350200) {
        CHECK(c->ecx==0x504000);x87_push(c,drift_speed);c->esp+=4;
    } else { fprintf(stderr,"unexpected dispatch %x\n",fn);abort(); }
}
void native_006E8870(Cpu *c);
void f_006E82B0(Cpu *c);
void f_006E8B40(Cpu *c);
void f_00401B50(Cpu *c) { (void)c;abort(); }
void f_0075CF60(Cpu *c) { (void)c;abort(); }
uint32_t call_guest(Cpu *c,uint32_t fn,int n,const uint32_t *args) {
    uint32_t sp=c->esp;
    for(int i=n-1;i>=0;--i){c->esp-=4;M32(c->esp)=args[i];}
    c->esp-=4;M32(c->esp)=0xfeedf00d;
    switch(fn) {
    case 0x561590:f_00561590(c);break;
    case 0x672c70:f_00672C70(c);break;
    case 0x76ac90:f_0076AC90(c);break;
    case 0x60cb50:f_0060CB50(c);break;
    case 0x764bc0:f_00764BC0(c);break;
    case 0x6e8870:native_006E8870(c);break;
    default:dispatch(c,fn);break;
    }
    c->esp=sp;return c->eax;
}
ORIGINALS
#include "simrate.c"
static Cpu cpu(void) {
    Cpu c={0};c.esp=0x80000;c.ecx=self;c.fs_base=0x7000;c.cw=0x37f;
    c.ebx=17;c.esi=29;c.edi=31;c.ebp=37;return c;
}
static void reset(void) {
    memset(G,0,GUEST_BYTES);
    CONSTANTS
    MF32(0x9c2478)=1;MF32(0x9c248c)=0;
    M32(0xb4cfe0)=self;M32(self+0x28)=0x320000;M32(0x320004)=0x330000;
    M32(0x340000)=0x360000;M32(0x360004)=0x350000;
    M32(0x340100)=0x360100;M32(0x360104)=0x350100;M32(0x360108)=0x350104;
    MF32(self+0x1c)=1;MF32(0x80004)=0.2f;
    posted=batches=cleanups=mode_updates=0;callback_dt=0;callback_speed=1;callback_mode=3;callbacks=1;
    intro_syncs=intro_loads=intro_starts=0;
}
/* 006BE570's frame around its native add; drift_scores stands for its gates. */
static const uint32_t drift=0x500000, combo=0x501000, tally=0x502000, dargs=0x503000, body=0x504000;
void native_006BE570(Cpu *c) {
    uint8_t cf=0,pf=0,af=0,zf=0,sf=0,of=0;(void)cf;(void)pf;(void)af;(void)zf;(void)sf;(void)of;
    c->esp-=0x3b8;c->esi=c->ecx;MF32(c->esp+0x24)=drift_speed;
    if(drift_scores) {
DRIFT_ADD
        c->esp+=4;
    }
    c->esp+=0x3b8+0x18;
}
static void drift_setup(void) {
    reset();M32(drift+0x70)=combo;M32(combo+0x2c)=tally;M32(body)=0x505000;M32(0x505000+0xa4)=0x350200;
    drift_speed=22;drift_scores=1;
}
static uint32_t drift_step(void (*run)(Cpu*,void(*)(Cpu*)),float dt,float amount) {
    Cpu c=cpu();c.ecx=drift;MF32(dargs)=dt;MF32(dargs+4)=amount;
    M32(c.esp)=0x1234;M32(c.esp+4)=dargs;M32(c.esp+8)=dargs+4;M32(c.esp+12)=body;M32(c.esp+16)=dargs+8;M32(c.esp+20)=dargs+12;
    if(run)run(&c,native_006BE570);else native_006BE570(&c);
    CHECK(c.esp==0x80000+24 && MF32(dargs+4)==amount && M32(0x80008)==dargs+4);
    return M32(tally+8);
}
/* 00449820's two task branches around their native fragments, in the native
 * frame (0x4C locals, four pushes): [esp+0x64] is dt, [esp+0x24] the fill factor. */
static const uint32_t pursuit=0x506000, think_task=0x1111, step_task=0x2222;
static float busted_factor;
void native_00449820(Cpu *c) {
    uint8_t cf=0,pf=0,af=0,zf=0,sf=0,of=0;(void)cf;(void)pf;(void)af;(void)zf;(void)sf;(void)of;
    uint32_t entry=c->esp;c->esi=c->ecx;c->esp-=0x5c;
    if(M32(entry+4)==M32(c->esi+0x40)) {
BUSTED_ADD
    } else {
        c->ebx=0;MF32(c->esp+0x24)=busted_factor;
BUSTED_CACHE
        x87_pop(c);
    }
    c->esp=entry+12;
}
static void busted_task(void (*run)(Cpu*,void(*)(Cpu*)),uint32_t task,float dt) {
    Cpu c=cpu();c.ecx=pursuit;M32(c.esp)=0x1234;M32(c.esp+4)=task;MF32(c.esp+8)=dt;
    if(run)run(&c,native_00449820);else native_00449820(&c);
    CHECK(c.esp==0x80000+12);
}
/* Seconds for the meter to fill 0 to 5 or drain 3 to 0, think task at 15 Hz. */
static double busted_time(void (*run)(Cpu*,void(*)(Cpu*)),int rate,int drain) {
    reset();METER_VALUES
    M32(pursuit+0x3c)=think_task;M32(pursuit+0x40)=step_task;MF32(pursuit+0x2c0)=1;MF32(0x1083bfc)=0;
    busted_factor=drain?0.0f:1.0f;MF32(pursuit+0x134)=drain?3.0f:0.0f;
    for(int k=1;k<100*rate;++k) {
        if((k-1)%(rate/15)==0)busted_task(run,think_task,1.0f/15);
        float cached=MF32(pursuit+0x138);
        busted_task(run,step_task,1.0f/rate);
        CHECK(MF32(pursuit+0x138)==cached);
        if(drain?MF32(pursuit+0x134)<=0.0f:MF32(pursuit+0x134)>=5.0f)return (double)k/rate;
    }
    return -1;
}
static void intro_setup(void) {
    M32(self+0x78)=0x1234;M32(0x80004)=0x1234;
    M32(self+0x31c)=3;M8(self+0x414)=1;M32(self+0x3cc)=0x410000;
}
/* Production clock with deterministic nanoseconds and interrupted Mach wait. */
#include <mach/mach_time.h>
#include <mach/kern_return.h>
int diag_on;
void diag_wait_for_crash(void) {}
void diag_warp_pass(Cpu *c) { (void)c; }
static uint64_t fake_now=1000000000ull, waited;
static int released, waits, held;
static double limit_ms;
uint64_t host_ticks(void) { return fake_now; }
PerfFrame perf_frames[PERF_RING]; volatile uint64_t perf_nframes;   /* carbon_fe_probe.h, never reached with diag off */
uint64_t diag_idle_ns[IDLE_N];
void gil_release(void) { CHECK(!released);released=1; }
void gil_acquire(void) { CHECK(released);released=0; }
int portmenu_hold(void) { return held; }
int rt_path_hold(void) { return 0; }
void portmenu_pass(Cpu *c) { (void)c; }
double render_loop_limit_ms(void) { return limit_ms; }
static kern_return_t fixture_wait(uint64_t deadline) {
    CHECK(released);waited=deadline;++waits;
    if(waits==1)return KERN_ABORTED;
    mach_timebase_info_data_t tb;mach_timebase_info(&tb);
    fake_now=deadline*tb.numer/tb.denom;return KERN_SUCCESS;
}
#define mach_wait_until fixture_wait
#include "clock.c"
#undef mach_wait_until
static void noop(Cpu *c) { (void)c; }
static int tire_wrapped;
void f_006DF6D0(Cpu *c) { if(tire_wrapped)carbon_simrate_checksign(c,native_006DF6D0);else native_006DF6D0(c); }
static void tire_fragment(Cpu *c) {
    uint8_t cf = 0, pf = 0, af = 0, zf = 0, sf = 0, of = 0; (void)cf; (void)pf; (void)af; (void)zf; (void)sf; (void)of;
    c->esi=c->ecx;c->ecx=0x131000u;c->esp-=0x28;
TIRE_STEP
    c->esp+=0x28+4;
}
/* One sliding tire over 1/60 s at the given step: torque x from rest (traction t),
 * or no torque with the slip following the wheel (slip = speed x radius). */
static float tire_run(int wrapped,int hz,float x,float t,float w0,int follow,float *torque) {
    const uint32_t tire=0x130000u;
    TIRE_VALUES
    memset(G+tire,0,0x200);memset(G+0x131000,0,0x100);
    MF32(tire+0xE0)=x;MF32(tire+0xC0)=0.33f;MF32(tire+0x10C)=t;MF32(tire+0xCC)=w0;
    tire_wrapped=wrapped;
    for(int i=0;i<hz/30;++i) {
        if(follow)MF32(tire+0xEC)=MF32(tire+0xCC)*0.33f;
        Cpu c=cpu();c.ecx=tire;MF32(c.esp+0x14)=1.0f/hz;MF32(c.esp-0x28+0x20)=0;
        if(wrapped)carbon_simrate_tire(&c,tire_fragment);else tire_fragment(&c);
        CHECK(c.esp==0x80000+4);
    }
    *torque=MF32(tire+0xF0);return MF32(tire+0xCC);
}
/* Burnout start: idle, a sub-threshold step, then the one-step breakaway slip. */
static uint32_t burnout_start(int wrapped,float dt,float slip,float *k) {
    const uint32_t b=0x120000;
    BURNOUT_VALUES
    memset(G+b,0,16);MF32(b+8)=1.0f;
    float slips[2]={0.0f,slip};
    for(int i=0;i<2;++i) {
        Cpu x=cpu();x.ecx=b;MF32(x.esp+4)=dt;MF32(x.esp+8)=0.05f;MF32(x.esp+12)=slips[i];M32(x.esp+16)=3;MF32(x.esp+20)=0;
        if(wrapped)carbon_simrate_burnout(&x,native_006EF990);else native_006EF990(&x);
        CHECK(x.esp==0x80000+0x18);
    }
    *k=MF32(b+8);return M32(b);
}
/* Cadence: one car on the native body step (006F64A0: the linear step of 006E8B40, then the clear and the
 * next step's gravity), an engine, and a chassis that adds one constant force per call through 006E8870. */
enum { CAD_CHASSIS=0x600000, CAD_ENGINE=0x600800, CAD_CAR=0x601000, CAD_BODY=0x602000, CAD_STATE=0x604000, CAD_RECORD=0x605000 };
static int cad_chassis_calls, cad_engine_calls;
static float cad_chassis_dt, cad_engine_dt, cad_force[2];
void f_006E82B0(Cpu *c) { native_006E82B0(c); }
void f_006E8B40(Cpu *c) {
    uint8_t cf = 0, pf = 0, af = 0, zf = 0, sf = 0, of = 0; (void)cf; (void)pf; (void)af; (void)zf; (void)sf; (void)of;
    uint32_t sp=c->esp,esi=c->esi,edi=c->edi,ebp=c->ebp;
    c->esi=M32(M32(c->ecx+0x70));
    if(!M8(c->esi+0x5d)) {
        c->esp=sp-0x54;
BODY_STEP
    }
    c->esp=sp+8;c->esi=esi;c->edi=edi;c->ebp=ebp;
}
static void cad_chassis(Cpu *c) {
    ++cad_chassis_calls;cad_chassis_dt=MF32(c->esp+4);
    uint32_t sp=c->esp,ecx=c->ecx;c->esp=sp-0x40;
    for(int i=0;i<3;++i){MF32(c->esp+0x20+4*i)=i<2?cad_force[i]:0;MF32(c->esp+0x2c+4*i)=i==2?40.0f:0;}
    uint32_t args[2]={c->esp+0x20,c->esp+0x2c};c->ecx=M32(ecx+0xcc);
    if(cad_force[0]!=0||cad_force[1]!=0)call_guest(c,0x6e8870,2,args);
    c->ecx=ecx;c->esp=sp+8;
}
static void cad_engine(Cpu *c) { ++cad_engine_calls;cad_engine_dt=MF32(c->esp+4);c->esp+=8; }
static void cad_setup(void) {
    reset();memset(carbon_cadence_cars,0,sizeof carbon_cadence_cars);carbon_step_count=100;
    M32(CAD_CHASSIS+0x40)=CAD_CAR;M32(CAD_ENGINE+0x40)=CAD_CAR;M32(CAD_CHASSIS+0xcc)=CAD_BODY+0x40;M32(CAD_CHASSIS+0xd0)=1;
    M32(CAD_BODY+0x70)=0x603000;M32(0x603000)=CAD_STATE;M32(CAD_BODY+0x78)=CAD_RECORD;M32(CAD_BODY+0x104)=CAD_BODY+0x104;
    MF32(CAD_RECORD+0xe4)=-9.8128f;MF32(CAD_STATE+0x2c)=1550;MF32(CAD_STATE+0x3c)=1.0f/1550;
    M16(CAD_STATE+0x1c)=0x240;M16(CAD_STATE+0x1e)=0x240;MF32(CAD_STATE+0x54)=-9.8128f*1550;
    cad_chassis_calls=cad_engine_calls=0;
}
static void cad_step(int wrapped,int hz) {
    ++carbon_step_count;
    Cpu e=cpu();e.ecx=CAD_ENGINE;MF32(e.esp+4)=1.0f/hz;
    if(wrapped)carbon_simrate_engine(&e,cad_engine);else cad_engine(&e);
    CHECK(e.esp==0x80000+8);
    Cpu c=cpu();c.ecx=CAD_CHASSIS;MF32(c.esp+4)=1.0f/hz;
    if(wrapped)carbon_simrate_chassis(&c,cad_chassis);else cad_chassis(&c);
    CHECK(c.esp==0x80000+8);
}
/* Whole steps of 1/hz under a forward force and the given upward force; returns the height, *v the vertical speed. */
static float cad_run(int wrapped,int hz,int steps,float up,float *v) {
    cad_setup();cad_force[0]=3000;cad_force[1]=up;
    for(int k=0;k<steps;++k) {
        cad_step(wrapped,hz);
        Cpu b=cpu();b.ecx=CAD_BODY;MF32(b.esp+4)=1.0f/hz;native_006F64A0(&b);CHECK(b.esp==0x80000+8);
    }
    *v=MF32(CAD_STATE+0x24);return MF32(CAD_STATE+0x14);
}
enum { AI_INPUT = 0x606000, AI_VTABLE = 0x607000, AI_SIM = 0x608000 };
static float ai_seen[2][3];
static Cpu ai_returned[2];
static void ai_read(Cpu *c, unsigned consumer) {
    void (*getters[])(Cpu *) = {native_0043BCE0, native_0043BD00, native_0043BCF0};
    Cpu reader = cpu();
    reader.ecx = M32(c->ecx + (consumer ? 0x54 : 0x108));
    for (unsigned i = 0; i < 3; ++i) {
        getters[i](&reader);
        ai_seen[consumer][i] = (float)reader.st[reader.top];
        x87_pop(&reader);
    }
    c->esp += 8;
}
static void ai_engine(Cpu *c) { ai_read(c, 0); }
static void ai_simple(Cpu *c) { ai_read(c, 1); }

static void ai_run(int wrapped, int hz, int steps, int local) {
    cad_setup();
    if (local) {
        M32(0xA9FF5C) = 0x609000;
        M32(0xA9FF64) = 1;
        M32(0x609000) = 0x609108;
        M32(0x609100) = AI_SIM;
        M32(0x609108) = 0x609200;
        M32(0x609204) = 0x0076E810;
        M32(CAD_CHASSIS + 0x2c) = AI_SIM;
    }
    M32(CAD_CHASSIS + 0x54) = M32(CAD_ENGINE + 0x108) = AI_INPUT;
    M32(CAD_CHASSIS + 0xd4) = 1;
    M32(AI_INPUT) = AI_VTABLE;
    M32(AI_VTABLE + 0x10) = 0x0043BCE0;
    for (int tick = 0; tick <= steps; ++tick) {
        ++carbon_step_count;
        float command[] = {tick / 8.0f, 1.0f - tick / 8.0f, tick / 16.0f};
        memcpy(G + AI_INPUT + 0xbc, command, sizeof command);
        Cpu engine = cpu(), chassis = cpu();
        engine.ecx = CAD_ENGINE;
        chassis.ecx = CAD_CHASSIS;
        MF32(engine.esp + 4) = 1.0f / hz;
        if (wrapped) carbon_simrate_engine(&engine, ai_engine);
        else ai_engine(&engine);
        MF32(chassis.esp + 4) = 1.0f / hz;
        if (wrapped) carbon_simrate_simple(&chassis, ai_simple);
        else ai_simple(&chassis);
        CHECK(engine.esp == 0x80008 && chassis.esp == 0x80008);
        CHECK(!memcmp(G + AI_INPUT + 0xbc, command, sizeof command));
        memcpy(&ai_returned[0], &engine, sizeof engine);
        memcpy(&ai_returned[1], &chassis, sizeof chassis);
    }
}

int main(void) {
    setenv("NFS_CARBON_PRECISE_PACE","0",1);  /* the plain absolute wait this fixture models */
    G=calloc(1,GUEST_BYTES);CHECK(G);
    if (getenv("FIXTURE_LOOK_LOCKSTEP")) {
        setenv("NFS_LOCKSTEP","1",1);
        setenv("BOOT_DIAG_LOOK_AB","wateron",1);
        reset();
        diag_on=1;
        M32(0xA99BBC)=6;
        M32(M32(0xB4CFE0)+0x24)=3;
        char shot[64]="/tmp/frame_00120.png";
        CHECK(!postfx_ab_shot(shot,sizeof shot));
        Cpu frame=cpu(), batch=cpu();
        carbon_prepare_real_timestep(&frame,noop);
        carbon_simrate_batch(&batch,native_00761150);
        printf("held lockstep ticks=%llu batches=%u\n",(unsigned long long)carbon_lock_ticks,batches);
        CHECK(!carbon_lock_ticks && !batches && batch.esp==0x80004);
        CHECK(postfx_ab_shot(shot,sizeof shot));
        carbon_prepare_real_timestep(&frame,noop);
        carbon_prepare_real_timestep(&frame,noop);
        batch=cpu();
        carbon_simrate_batch(&batch,native_00761150);
        CHECK(carbon_lock_ticks==1 && batches==1);
        free(G);
        return 0;
    }
    const char *preset = getenv("NFS_SIMHZ_PRESET"), *rate = getenv("NFS_SIMHZ");
    int preset_on = preset && !strcmp(preset, "120");
    int enabled = rate || preset_on;
    int hz=carbon_sim_hz();float step=1.0f/hz;
    CHECK(carbon_simrate_enabled() == enabled);
    if (preset_on) CHECK(hz == (rate ? atoi(rate) : 120));
    int cadence=hz>60&&hz%60==0;   /* these rates keep the force model on 1/60 s: the per-term scalings pass through */
    if(!enabled) {
        /* No guest byte changes added by any wrapper, including scratch stack. */
        void (*hooks[])(Cpu*,void(*)(Cpu*))={carbon_simrate_construct,carbon_simrate_task,carbon_simrate_batch,carbon_simrate_advance,carbon_simrate_intro};
        void (*native[])(Cpu*)={native_00764980,native_00760C70,native_00761150,native_0076ACE0,native_00769A20};
        uint8_t *saved=malloc(GUEST_BYTES);CHECK(saved);
        for(int k=0;k<5;++k) {
            reset();if(k==4)intro_setup();Cpu a=cpu();native[k](&a);memcpy(saved,G,GUEST_BYTES);
            reset();if(k==4)intro_setup();Cpu b=cpu();hooks[k](&b,native[k]);
            CHECK(!memcmp(&a,&b,sizeof a));CHECK(!memcmp(saved,G,GUEST_BYTES));
            reset();memcpy(saved,G,GUEST_BYTES);b=cpu();hooks[k](&b,noop);
            CHECK(!memcmp(saved,G,GUEST_BYTES));
        }
        reset();intro_setup();for(int i=0;i<2;++i){Cpu c=cpu();carbon_simrate_intro(&c,native_00769A20);}
        printf("intro two-call count=%u (unset)\n",M32(self+0x41c));CHECK(M32(self+0x41c)==2);
        /* The busted wrapper adds nothing unset, even at 120 calls a second. */
        for(int drain=0;drain<2;++drain){
            double a=busted_time(NULL,120,drain);memcpy(saved,G,GUEST_BYTES);
            double b=busted_time(carbon_simrate_busted,120,drain);CHECK(a==b && !memcmp(saved,G,GUEST_BYTES));
        }
        for(int r=60;r<=120;r+=60) {
            float ka,kb;reset();uint32_t na=burnout_start(0,1.0f/r,7.38889f,&ka);memcpy(saved,G,GUEST_BYTES);
            reset();uint32_t nb=burnout_start(1,1.0f/r,7.38889f,&kb);CHECK(na==nb && ka==kb && !memcmp(saved,G,GUEST_BYTES));
        }
        for(int r=60;r<=120;r+=60) for(int f=0;f<2;++f) {
            float ta,tb;reset();float wa=tire_run(0,r,f?0:1000,f?0.5f:0,f?10:0,f,&ta);memcpy(saved,G,GUEST_BYTES);
            reset();float wb=tire_run(1,r,f?0:1000,f?0.5f:0,f?10:0,f,&tb);CHECK(wa==wb && ta==tb && !memcmp(saved,G,GUEST_BYTES));
        }
        {
            float va,vb,ya=cad_run(0,120,4,20000,&va);int calls=cad_chassis_calls+cad_engine_calls;memcpy(saved,G,GUEST_BYTES);
            float yb=cad_run(1,120,4,20000,&vb);
            CHECK(ya==yb && va==vb && calls==cad_chassis_calls+cad_engine_calls && !memcmp(saved,G,GUEST_BYTES));
        }
        Cpu native_ai[2];
        ai_run(0, 120, 2, 0);memcpy(saved,G,GUEST_BYTES);memcpy(native_ai,ai_returned,sizeof native_ai);
        ai_run(1, 120, 2, 0);CHECK(!memcmp(saved,G,GUEST_BYTES));
        CHECK(!memcmp(native_ai,ai_returned,sizeof native_ai));
        CHECK(ai_seen[0][0] == 0.25f && ai_seen[1][0] == 0.25f);
        free(saved);puts("unset byte differences=0");free(G);return 0;
    }
    reset();intro_setup();
    /* A full rational period measures the fractional count exactly. */
    int period=hz;while(period%60)period+=hz;period/=60;
    for(int i=0;i<period;++i){Cpu c=cpu();carbon_simrate_intro(&c,native_00769A20);CHECK(c.esp==0x8000c);}
    printf("intro count=%u calls=%d per-call=%.8g\n",M32(self+0x41c),period,(double)M32(self+0x41c)/period);
    CHECK(M32(self+0x41c)==(unsigned)(period*60/hz));
    CHECK(intro_syncs==period && intro_loads==period && !intro_starts);
    /* Native counter reset, wrong task, other state and blocked
     * resource readiness must retain their native work and branch behavior. */
    reset();intro_setup();M32(self+0x41c)=9;
    Cpu ic=cpu();M32(ic.esp+4)=0;carbon_simrate_intro(&ic,native_00769A20);CHECK(M32(self+0x41c)==9 && !intro_syncs);
    M32(0x80004)=0x1234;M32(self+0x31c)=5;ic=cpu();carbon_simrate_intro(&ic,native_00769A20);CHECK(M32(self+0x41c)==9);
    reset();intro_setup();M8(self+0x448)=1;
    for(int i=0;i<hz;++i){ic=cpu();carbon_simrate_intro(&ic,native_00769A20);}
    CHECK(M32(self+0x41c)==60 && !intro_starts && intro_loads==hz);
    M8(self+0x448)=0;ic=cpu();carbon_simrate_intro(&ic,native_00769A20);CHECK(intro_starts==1 && M32(self+0x41c)==60);
    reset();intro_setup();int intro_calls=0;
    while(!intro_starts && intro_calls<1000){ic=cpu();carbon_simrate_intro(&ic,native_00769A20);++intro_calls;}
    CHECK(intro_starts==1 && fabs((intro_calls-1.0)/hz-31.0/60)<=1.0/hz+1e-7);
    printf("intro starts after %d calls, wait=%.9g\n",intro_calls,(intro_calls-1.0)/hz);
    reset();Cpu c=cpu();carbon_simrate_construct(&c,native_00764980);
    printf("hz=%d step=%.10g\n",hz,MF32(self+0x14));
    CHECK(MF32(0x9ebb6c)==step && MF32(self+0x14)==step);
    CHECK(M32(0x9cbc14)==0x3c888889 && c.esp==0x80004);
    reset();c=cpu();MF32(c.esp+4)=1;carbon_simrate_batch(&c,native_00761150);
    printf("catch-up=%u\n",posted);CHECK(posted==8u*(unsigned)hz/60 && batches==1);
    CHECK(MF32(0xb4d7ec)==0 && c.esp==0x80004);
    reset();c=cpu();MF32(c.esp+4)=step*0.25f;
    carbon_simrate_batch(&c,native_00761150);CHECK(batches==0 && MF32(0xb4d7ec)==step*0.25f);
    c=cpu();MF32(c.esp+4)=step;carbon_simrate_batch(&c,native_00761150);
    CHECK(posted==1 && fabsf(MF32(0xb4d7ec)/step-0.25f)<1e-5f);
    reset();M32(0xb4cfe0)=0;c=cpu();carbon_simrate_batch(&c,native_00761150);CHECK(!batches && !MF32(0xb4d7ec));
    reset();c=cpu();MF32(c.esp+8)=0.5f;MF32(c.esp+16)=3;
    carbon_simrate_task(&c,native_00760C70);
    printf("task-rate=%.8g task-delay=%.8g\n",MF32(self),-MF32(self+8));
    CHECK(MF32(self)==0.5f*60/hz && MF32(self+8)==-3);
    reset();c=cpu();MF32(c.esp+8)=1;MF32(c.esp+16)=3;
    carbon_simrate_task(&c,native_00760C70);
    printf("every-tick-delay=%.8g\n",-MF32(self+8));
    CHECK(MF32(self)==1 && fabsf(MF32(self+8)+3.0f*hz/60)<1e-5f);
    for(int mode=0;mode<4;++mode) {
        reset();c=cpu();callback_speed=0.75f;
        if(mode==0)M32(self+0x28)=0;
        if(mode==1)callbacks=0;
        if(mode==2)callback_mode=2;
        carbon_simrate_advance(&c,native_0076ACE0);
        CHECK(cleanups==1 && c.esp==0x80004 && c.top==7);
        CHECK(c.ebx==17 && c.esi==29 && c.edi==31 && c.ebp==37);
        CHECK(MF32(self+0x14)==(mode<2?step:step*0.75f));
        if(mode>=2)CHECK(callback_dt==step && mode_updates==1);
        CHECK(fabs(c.st[c.top]-(mode==3?step*0.75:0))<1e-8);
    }
    /* Selected pure slot policy: Off is one step; lower limits group steps. */
    const double limits[]={0,1.0/120,1.0/60,1.0/40};
    for(int i=0;i<4;++i) {
        uint64_t now=1000000000,deadline=now;
        int k=looppace_ticks(step,limits[i]);
        uint64_t next=looppace_deadline(deadline,now,step,0.5f,limits[i],k,0);
        CHECK(next>now);
        CHECK(looppace_deadline(next,now+1000000000,step,0.5f,limits[i],k,0)==now+1000000000);
        CHECK(looppace_deadline(next,now,step,0.5f,limits[i],k+1,0)==now);
    }
    /* Execute the selected production clock, including its accumulator read. */
    for(int i=0;i<4;++i) {
        reset();limit_ms=limits[i]*1000;fake_now=1000000000ull;
        carbon_frame_limit_apply(i);carbon_previous_ticks=100;
        M32(0xb4cfd4)=100;MF32(0xb4d7ec)=step*0.25f;
        carbon_picture_wait();CHECK(carbon_deadline==fake_now);
        uint64_t now=fake_now, old=carbon_deadline;
        int k=looppace_ticks(step,limits[i]);M32(0xb4cfd4)+=k;
        uint64_t expected=looppace_deadline(old,now,step,0.25f,limits[i],k,0);
        int before=waits;carbon_picture_wait();CHECK(waits>before && !released);
        CHECK(carbon_deadline==expected && fake_now>=now);
        CHECK(waited>0);
        /* Catch-up skips sleep; the next frame can recover its slot. */
        before=waits;M32(0xb4cfd4)+=k+1;carbon_picture_wait();CHECK(waits==before);
    }
    reset();diag_on=1;M32(0xa99bbc)=6;carbon_previous_ticks=100;
    uint64_t frames=carbon_frames, one=carbon_one;M32(0xb4cfd4)=101;
    carbon_picture_wait();CHECK(carbon_frames==frames+1 && carbon_one==one+1);
    held=1;M32(0xb4cfd4)++;carbon_picture_wait();CHECK(carbon_frames==frames+1);
    held=0;M32(0xa99bbc)=3;carbon_picture_wait();CHECK(carbon_frames==frames+1);
    diag_on=0;M32(0xa99bbc)=6;carbon_picture_wait();CHECK(carbon_frames==frames+1);
    /* Drift points over single second: the carry keeps the native 1/60 s truncation. */
    int carry=enabled&&hz>60;
    uint32_t ref=0,plain=0,got=0,single;
    drift_setup();for(int i=0;i<60;++i)ref=drift_step(NULL,1.0f/60,1);CHECK(ref==180);
    drift_setup();single=drift_step(NULL,step,1);
    drift_setup();for(int i=0;i<hz;++i)plain=drift_step(NULL,step,1);
    drift_setup();for(int i=0;i<hz;++i)got=drift_step(carbon_simrate_drift,step,1);
    CHECK(fabsf(MF32(combo+0x20)-1)<0.001f);
    printf("drift 1 s: native60=%u plain=%u wrapped=%u\n",ref,plain,got);
    if(carry){CHECK(plain<ref);CHECK(got==ref);}else CHECK(got==plain);
    if(carry) {
        /* A step that does not score banks nothing; only the slot's last step counts. */
        drift_setup();
        for(int i=0;i<hz/60;++i){drift_scores=i==hz/60-1;got=drift_step(carbon_simrate_drift,step,1);}
        CHECK(got==single);
    }
    /* Diagnostics count the same points and change none of them. */
    drift_setup();diag_on=1;for(int i=0;i<64;++i)got=drift_step(carbon_simrate_drift,step,1);diag_on=0;
    unsigned dh,ds,dz,dp,dn,dr,du;double de;
    CHECK(sscanf(drift_line,"simrate drift: hz=%u steps=%u zero=%u points=%u plain=%u exact=%lf rate500=%u unmatched=%u",&dh,&ds,&dz,&dp,&dn,&de,&dr,&du)==8);
    CHECK(dh==(unsigned)hz && ds==64 && !dr && !du && dn==64*single && dp==got);
    CHECK(got==(carry?3u*(64*60/hz):64*single) && de>dn && de<dn+64);
    /* Busted meter: fill and drain keep their per-second rate at any step rate. */
    for(int drain=0;drain<2;++drain) {
        double ref=busted_time(NULL,60,drain), plain=busted_time(NULL,hz,drain), got=busted_time(carbon_simrate_busted,hz,drain);
        printf("busted %s: native60=%.4f s plain=%.4f s wrapped=%.4f s\n",drain?"drain":"fill",ref,plain,got);
        CHECK(ref>0 && got>0);
        /* A crossing is resolved to whole steps: 1 % or one step, whichever is larger. */
        if(enabled&&hz!=60)CHECK(fabs(got-ref)<=fmax(0.01*ref,1.0/hz+1e-9));else CHECK(got==plain);
    }
    /* Burnout start: the fishtail count (the drive forces' count & 3) matches 60 Hz. */
    {
        float k60,kn,kw;reset();
        uint32_t n60=burnout_start(0,1.0f/60,17.97581f,&k60);
        CHECK(n60==5 && fabsf(k60-0.508743f)<1e-5f);
        float slip=hz==120?5.11652f:(float)(17.97581*(1.0-pow(0.5,60.0/hz))/(0.5*hz/60.0));
        uint32_t plain=burnout_start(0,step,slip,&kn), got=burnout_start(1,step,slip,&kw);
        printf("burnout hz=%d slip=%.5f native60 count=%u k=%.4f plain count=%u k=%.4f wrapped count=%u k=%.4f\n",
               hz,slip,n60,k60,plain,kn,got,kw);
        if(hz!=60&&!cadence){if(slip>0.5f)CHECK(got==n60 && fabsf(kw-k60)<=0.01f*k60);}else CHECK(got==plain && kw==kn);
    }
    /* Tire: over 1/60 s the torque average and the slip removal keep their 60 Hz retention. */
    if(hz%30==0) {
        float t60,tp,tw,s60,sp,sw;reset();
        tire_run(0,60,1000,0,0,0,&t60);float pt;tire_run(0,hz,1000,0,0,0,&tp);tire_run(1,hz,1000,0,0,0,&tw);
        s60=tire_run(0,60,0,0.5f,10,1,&pt);sp=tire_run(0,hz,0,0.5f,10,1,&pt);sw=tire_run(1,hz,0,0.5f,10,1,&pt);
        printf("tire hz=%d torque native60=%.4f plain=%.4f wrapped=%.4f; slip native60=%.4f plain=%.4f wrapped=%.4f\n",hz,t60,tp,tw,s60,sp,sw);
        CHECK(fabsf(t60-750)<1e-3f && fabsf(s60-5.625f)<1e-4f);
        if(hz!=60&&!cadence)CHECK(fabsf(tw-t60)<=1e-4f*t60 && fabsf(sw-s60)<=1e-4f*s60);else CHECK(tw==tp && sw==sp);
    }
    /* Cadence: two 1/60 s slots on 20 kN of suspension force, and in free fall, against two native 60 Hz steps. */
    for(int fall=0;fall<2;++fall) {
        float v60,vp,vw,up=fall?0:20000,y60=cad_run(0,60,2,up,&v60),yp=cad_run(0,hz,2*hz/60,up,&vp),yw=cad_run(1,hz,2*hz/60,up,&vw);
        printf("cadence hz=%d %s height after 2/60 s (mm): native60=%.4f plain=%.4f wrapped=%.4f; chassis calls=%d engine calls=%d dt=%.6f\n",
               hz,fall?"fall":"load",y60*1000,yp*1000,yw*1000,cad_chassis_calls,cad_engine_calls,cad_chassis_dt);
        if(cadence) {
            CHECK(fabsf(yp-y60)>0.05f*fabsf(y60));
            CHECK(cad_chassis_calls==2 && cad_engine_calls==2 && fabsf(cad_chassis_dt*60-1)<1e-6f && fabsf(cad_engine_dt*60-1)<1e-6f);
            CHECK(fabsf(yw-y60)<=1e-4f*fabsf(y60) && fabsf(vw-v60)<=1e-4f*fabsf(v60));
        } else CHECK(yw==yp && vw==vp && cad_chassis_calls==2*hz/60 && cad_engine_calls==2*hz/60);
    }
    if (cadence) {
        int steps = hz / 60;
        ai_run(1, hz, steps, 0);
        float steer = (steps + 1) / 16.0f;
        printf("AI cadence hz=%d steer engine=%.4f simple=%.4f mean=%.4f\n",
               hz, ai_seen[0][0], ai_seen[1][0], steer);
        for (unsigned consumer = 0; consumer < 2; ++consumer) {
            CHECK(ai_seen[consumer][0] == steer);
            CHECK(ai_seen[consumer][1] == 1.0f - steer);
            CHECK(ai_seen[consumer][2] == steer / 2.0f);
        }
        ai_run(0, hz, steps, 1);
        uint8_t *saved = malloc(GUEST_BYTES);
        CHECK(saved);
        Cpu native_ai[2];
        memcpy(saved,G,GUEST_BYTES);
        memcpy(native_ai,ai_returned,sizeof native_ai);
        ai_run(1, hz, steps, 1);
        CHECK(!memcmp(saved,G,GUEST_BYTES));
        CHECK(!memcmp(native_ai,ai_returned,sizeof native_ai));
        free(saved);
        CHECK(ai_seen[0][0] == steps / 8.0f && ai_seen[1][0] == steps / 8.0f);
    }
    /* Inside a slot a sleeping body stays asleep and a body in its no-gravity state keeps it: nothing is added. */
    if(cadence) for(int state=0;state<2;++state) {
        float v;cad_run(1,hz,1,0,&v);cad_force[0]=0;
        if(state)M8(CAD_STATE+0x1c)|=2,M8(CAD_STATE+0x1e)|=2;else M8(CAD_STATE+0x5d)=1;
        MF32(CAD_STATE+0x54)=0;cad_step(1,hz);
        CHECK(cad_chassis_calls==1 && MF32(CAD_STATE+0x54)==0 && M8(CAD_STATE+0x5d)==(state?0:1) && (M8(CAD_STATE+0x1c)&2)==(state?2:0));
    }
    /* Real-time carry: 1,200 passes of exactly one step. Native 006B4D49-006B4DD5 (the units handed out, the units
     * taken off the carry) modelled with the image's constants; the hook's call follows it as in the game. Native
     * hands out 1.011 x the time it takes at 120 Hz (the broken control's row); with the carry fix it is 1. */
    {
        reset();RT_VALUES
        float carry=0;double handed=0;
        for(int k=0;k<1200;++k) {
            float t=carry+step;
            int n=(int)(t*MF32(0x9E31E4)+MF32(0x9C2888)),m=(int)((float)n*MF32(0x9D6354)+MF32(0x9C2888));
            float native=t-(float)m*MF32(0x9C2664);
            MF32(0xA996EC)=native;M32(0xA996E4)=(uint32_t)n;
            M32(0xA99660)=1;carbon_simrate_real_time();CHECK(MF32(0xA996EC)==native);   /* recorded input: no carry */
            M32(0xA99660)=0;carbon_simrate_real_time();
            carry=MF32(0xA996EC);handed+=(double)n*MF32(0x9E31E0);
        }
        double ratio=handed/(1200.0*step-carry);
        printf("realtime handed/taken=%.4f ",ratio);
        CHECK(fabs(ratio-1)<1e-4);
    }
    puts("SIMRATE PASS");free(G);return 0;
}
'''


def main():
    image_path = HERE / 'out/carbon-base/image.json'
    if not image_path.is_file():
        print('SKIP: Carbon outputs absent'); return 3
    sys.path.insert(0, str(HERE))
    import recomp
    image = json.loads(image_path.read_text())
    pe = recomp.PE(image['exe'], expected_sha256=image['sha256'])
    # The native engine and chassis pass these two fields to the throttle getter.
    assert pe.read(0x006E4440, 6).hex() == '8b8608010000'
    assert pe.read(0x006EE44E, 3).hex() == '8b4b54'
    constants = (0x9EBB6C, 0x9EC0A8, 0x9CBC14, 0x9EBB68, 0x9E29C4, 0x9E250C)
    raw = b''.join(pe.read(a, 4) for a in constants)
    assert hashlib.sha256(raw).hexdigest() == 'aa1aae863e824bd54217da53db1617a6b25558d0289ede70ead23ba50a9802a7'
    initializers = '\n'.join(f'M32(0x{a:X})=0x{int.from_bytes(pe.read(a,4), "little"):08X}u;' for a in constants)
    harness = HARNESS.replace('ORIGINALS', '\n'.join(original(a) for a in FRAGMENTS)).replace('CONSTANTS', initializers)
    harness = harness.replace('BURNOUT_VALUES', ''.join(
        f'M32(0x{a:X})=0x{int.from_bytes(pe.read(a,4), "little"):08X}u;' for a in BURNOUT + tuple(0xA637BC + 4 * i for i in range(12))))
    assert pe.read(0xA63A88, 8).hex() == 'bc37a60006000000'
    harness = harness.replace('DRIFT_ADD', drift_add())
    harness = harness.replace('TIRE_STEP', drift_add(TIRE_STEP)).replace('BODY_STEP', drift_add(BODY_STEP))
    tire = (0x9C2478, 0x9C2888, 0xA63590, 0xA63594)
    harness = harness.replace('TIRE_VALUES', ''.join(f'M32(0x{a:X})=0x{int.from_bytes(pe.read(a,4), "little"):08X}u;' for a in tire))
    harness = harness.replace('BUSTED_ADD', drift_add(BUSTED_ADD)).replace('BUSTED_CACHE', drift_add(BUSTED_CACHE))
    busted = (0x9C2D68, 0x9C2A3C, 0x9C2880)   # 0.25 fill share, x4 variant, -0.5 drain
    assert b''.join(pe.read(a, 4) for a in busted).hex() == '0000803e00008040000000bf'
    harness = harness.replace('METER_VALUES', ''.join(f'M32(0x{a:X})=0x{int.from_bytes(pe.read(a,4), "little"):08X}u;' for a in busted))
    realtime = (0x9E31E4, 0x9C2888, 0x9D6354, 0x9C2664, 0x9E31E0)   # 3600, 0.5, 10/9, 1/4000, 1/3600
    assert b''.join(pe.read(a, 4) for a in realtime).hex() == '000061450000003fe4388e3f6f128339b4a29139'
    assert hashlib.sha256(pe.read(0x6B4D49, 0x96)).hexdigest() == '8aea5d1a16c0173669da108d7f028d475d71eb948c3a04959443dc7dde7b1b41'
    harness = harness.replace('RT_VALUES', ''.join(f'M32(0x{a:X})=0x{int.from_bytes(pe.read(a,4), "little"):08X}u;' for a in realtime))
    source = (PRIVATE / 'carbon_simrate.c').read_text()
    present = (PRIVATE / 'game_picture_present.h').read_text()
    assert '*carbon_frame_limit_choice || carbon_simrate_enabled()' in present
    clock = (PRIVATE / 'carbon_picture_clock.c').read_text()
    assert 'carbon_fe_probe' not in clock, 'FE sampling belongs to the frame adapter'
    assert 'looppace_deadline(' in clock and 'MF32(0x00B4D7ECu) / step' in clock
    assert 'original(c);\n    carbon_simrate_real_time();\n' in clock, 'the real-time carry follows the native preparer'
    assert 's->sim_hz = carbon_sim_hz();' in (ROOT / 'runtime/overlay.m').read_text()
    feature = json.loads((PRIVATE / 'features/picture_09.json').read_text())
    assert feature['bindings']['carbon_simrate.c']['sha256'] == hashlib.sha256(source.encode()).hexdigest()
    hooks = json.loads((PRIVATE / 'hooks/picture_09.json').read_text())['hooks']
    assert {r['address'] for r in hooks} == set(FRAGMENTS) - CALLEES | {'006BE570', '00449820', '006EE920', '00703A70', '006FFE60', '00704620', '0045E690'}
    for row in hooks:
        witness = row['witness']
        assert hashlib.sha256(pe.read(int(row['address'],16), witness['length'])).hexdigest() == witness['sha256']
    for variant in ('good', 'pass-through', 'intro-pass-through', 'drift-pass-through', 'busted-pass-through',
                    'burnout-pass-through', 'tire-pass-through', 'cadence-pass-through', 'cadence-gravity-always',
                    'ai-latest-only', 'realtime-pass-through', 'lockstep-ignore-hold'):
        with tempfile.TemporaryDirectory(prefix='picture09-') as td:
            tmp = Path(td)
            selected = source
            if variant == 'pass-through':
                selected = selected.replace('if (!carbon_simrate_enabled()) { original(c); return; }', 'if (1) { original(c); return; }')
            if variant == 'intro-pass-through':
                selected = selected.replace('if (!carbon_simrate_enabled() || carbon_sim_hz() == 60)', 'if (1)')
            if variant == 'drift-pass-through':
                assert 'int carry = carbon_simrate_enabled() && hz > 60;' in selected
                selected = selected.replace('int carry = carbon_simrate_enabled() && hz > 60;', 'int carry = 0;')
            if variant == 'busted-pass-through':
                old = 'carbon_sim_hz() == 60 || M32(c->esp + 4u) != M32(self + 0x40u)'
                assert old in selected
                selected = selected.replace(old, '1')
            if variant == 'burnout-pass-through':
                old = 'if (idle && carbon_tire_rate() && slip > MF32(0x009C2888u)) {'
                assert selected.count(old) == 1
                selected = selected.replace(old, 'if (0) {')
            if variant == 'tire-pass-through':
                old = 'if (!carbon_tire_rate()) { original(c); return; }'
                assert selected.count(old) == 1
                selected = selected.replace(old, 'if (1) { original(c); return; }')
            if variant == 'cadence-pass-through':
                old = 'if (!carbon_cadence_rate()) { original(c); return; }'
                assert selected.count(old) == 2
                selected = selected.replace(old, 'if (1) { original(c); return; }')
            if variant == 'realtime-pass-through':
                old = 'if (!carbon_simrate_enabled() || M32(0x00A99660u)) return;'
                assert selected.count(old) == 1
                selected = selected.replace(old, 'return;')
            if variant == 'lockstep-ignore-hold':
                guard = 'if (diag_on && carbon_look_holds_sim()) {'
                assert selected.count(guard) == 1
                selected = selected.replace(guard, 'if (0) {')
            if variant == 'ai-latest-only':
                old = 'if (!slot || !slot->ai_samples || slot->ai_input != input) {'
                assert selected.count(old) == 1
                selected = selected.replace(old, 'if (1) {')
            if variant == 'cadence-gravity-always':
                old = '!M8(state + 0x5Du) && !(M8(state + 0x1Eu) & 2u) ? '
                assert selected.count(old) == 1
                selected = selected.replace(old, '1 ? ')
            (tmp / 'simrate.c').write_text(selected)
            (tmp / 'clock.c').write_text(clock)
            (tmp / 'fixture.c').write_text(harness)
            command = ['clang', '-O1', '-fsanitize=address,undefined', '-I', str(tmp), '-I', str(ROOT / 'runtime'), '-I', str(HERE), '-I', str(PRIVATE), str(tmp / 'fixture.c'), '-o', str(tmp / 'fixture')]
            result = subprocess.run(command, capture_output=True, text=True)
            assert result.returncode == 0, result.stderr[-5000:]
            if variant in ('good', 'lockstep-ignore-hold'):
                env = dict(os.environ, FIXTURE_LOOK_LOCKSTEP='1')
                result = subprocess.run([str(tmp / 'fixture')], env=env, capture_output=True, text=True)
                expected = 0 if variant == 'good' else 1
                print(variant, result.stdout.strip())
                assert f'held lockstep ticks={expected} batches={expected}' in result.stdout, result.stderr
                assert result.returncode == expected, result.stderr
                if variant == 'lockstep-ignore-hold':
                    continue
            rates = ((None, '120', '30', '60', '480', 'bad', '120suffix') if variant == 'good' else
                     ('30',) if variant in ('burnout-pass-through', 'tire-pass-through') else ('120',))
            cases = [(rate, None) for rate in rates]
            if variant == 'good':
                cases += [(None, 'off'), (None, '120'), ('60', '120'), ('30', '120')]
            for rate, preset in cases:
                env = dict(os.environ)
                env.pop('NFS_SIMHZ', None)
                env.pop('NFS_SIMHZ_PRESET', None)
                if rate is not None: env['NFS_SIMHZ'] = rate
                if preset is not None: env['NFS_SIMHZ_PRESET'] = preset
                result = subprocess.run([str(tmp / 'fixture')], env=env, capture_output=True, text=True)
                print(variant, 'NFS_SIMHZ=' + str(rate), 'preset=' + str(preset),
                      'exit=' + str(result.returncode), result.stdout.strip())
                assert result.returncode == (0 if variant == 'good' else 1), result.stderr[-3000:]
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
