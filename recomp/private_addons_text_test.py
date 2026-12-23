"""Carbon keyboard adapter executes native validation/edit/accept/cancel bodies.
Dependencies: carbon_addons_host_text.c onscreen_keyboard.c "addons_host_text.json".
No emulation, window or game. Begin witnesses bind the archive hook to the image.
Good 66 checks / 0 failures; original missing bridge 41 / 36, missing
generation invalidation 67 / 2. Controller ownership has an independent control. Native accept=1 and cancel=2; both original=0.

Alias with console controls: A must accept with the original three characters.
Main leaves the field active with four characters. X types in the alias field.
The first A press after keyboard entry must also accept without a stick nudge.
Accept queues two native front-end messages. The field-only control queues zero
and leaves the alias dialog open in the guarded replay.

Closing the alias pad (Triangle) hides it and keeps the native field and its draft:
cancel calls 0 (main: 1 and the field is cleared, so the dialog is stuck on NAME + OK),
Back then reaches the game, and a confirm press brings the pad back with the draft
(main: no pad). Control without the hide (alias-close): 1 failure.

Blank new alias + pad A (seed disabled / enabled) creates 0/1 career profiles
at the fixture's FE boundary and leaves the entry field active/inactive.
"""
from pathlib import Path
from hashlib import sha256
import re, subprocess, sys, tempfile
ROOT=Path(__file__).resolve().parents[1];RT=ROOT/'runtime';PRIVATE=ROOT/'recomp/private_runtime'
FUNCTIONS=['00570340','005702E0','00570310','005BAE30','005836C0','00583760','005BAD00',
           '005C5260','005A0030','005A00B0','00570250','00590FC0','00578BB0',
           '00471330','0049B1B0','00471200']
MAIN_TYPE = '            if (edge & 1) osk_choose();'
MAIN_ACCEPT = '            if (edge & 4) osk_queue(s->generation, OSK_ACCEPT, 0);'
MAIN_BUTTONS_SHA = 'b8250ef700722dd92b8f29b9dfa2168fe08a3542b36880e8ad47d10cb46ddd5b'
HARNESS=r'''
#include "funcs.h"
#include "host.h"
#include "onscreen_keyboard.h"
#include "carbon_pad_layout.h"
#include <pwd.h>
#include <stdlib.h>
#include <stdio.h>
static int failures,checks,physical_input=1,menu,accepted,cancelled,alias_messages;
static uint64_t ticks;
static int pad_layout=CARBON_LAYOUT_XBOX;
static const char *account_name = "a._b-12345678901234567";
static unsigned career_creations, refreshes;
enum { PROFILE=0x270000, EMPTY_STRING=0x009C2494 };
static int fixture_getpwuid_r(uid_t uid, struct passwd *record, char *buffer,
                            size_t size, struct passwd **result){
 (void)uid;
 (void)buffer;
 (void)size;
 *result=NULL;
 if(account_name){
  record->pw_name=(char *)account_name;
  *result=record;
 }
 return 0;
}
int carbon_pad_layout_get(void){return pad_layout;}
uint8_t *G;
int diag_on;
#define CHECK(x) do{++checks;if(!(x)){++failures;fprintf(stderr,"FAIL %d %s\n",__LINE__,#x);}}while(0)
int prompts_last_input(void){return physical_input;}
void prompts_input(int p){physical_input=p;}
int portmenu_is_open(void){return menu;}
uint64_t host_ticks(void){return ticks;}
void diag_event(const char *fmt,...){(void)fmt;}
void bad_jump(Cpu *c,uint32_t t){(void)c;fprintf(stderr,"jump %x\n",t);exit(2);}
void abi_violation(Cpu *c,uint32_t fn,uint32_t b,uint32_t s,uint32_t i,uint32_t p,uint32_t sp){(void)c;(void)b;(void)s;(void)i;(void)p;(void)sp;fprintf(stderr,"ABI %x\n",fn);exit(2);}
void f_00471840(Cpu *c){uint32_t s=arg(c,0),n=0;while(M16(s+2*n))++n;c->eax=n;c->esp+=4;}
void f_005AFF30(Cpu *c){(void)c;++refreshes;}
void f_006A1590(Cpu *c){(void)c;}
void f_005F77C0(Cpu *c){c->esp+=8;}
void f_005F2960(Cpu *c){unsigned message=arg(c,0);if(message==0xDA5B8712)++accepted;else if(message==0xC9D30688)++cancelled;else CHECK(0);c->esp+=20;}
void dispatch(Cpu *c,uint32_t f){CHECK(f==0x00570250);f_00570250(c);}
#include "native.inc"
static void alias_confirm(Cpu *c);
uint32_t call_guest(Cpu *c,uint32_t f,int n,const uint32_t *args){
 if(f==0x005983F0u){
  CHECK(c->ecx==0x200000 && n==1 && args[0]==0x240000);
  return 0x220000;
 }
 if(f==0x005F2960u){
  CHECK(c->ecx==0x210000 && n==5 && args[0]==0x0C407210u && args[2]==0x220000 && args[4]==1);
  if((alias_messages++ & 1)==0){
   CHECK(args[1]==0 && args[3]==0x230000);
  }else{
   CHECK(args[1]==0x230000 && args[3]==0xFFFFFFFBu);
   alias_confirm(c);
  }
  return 0;
 }
 c->esp-=128+4*n;M32(c->esp)=0;for(int i=0;i<n;i++)M32(c->esp+4+4*i)=args[i];
 switch(f){case 0x570340:f_00570340(c);break;case 0x5C5260:f_005C5260(c);break;case 0x5A00B0:f_005A00B0(c);break;case 0x5A0030:f_005A0030(c);break;case 0x5BAD00:f_005BAD00(c);break;case 0x5AFF30:f_005AFF30(c);break;default:CHECK(0);}return c->eax;
}
#include "onscreen_keyboard.c"
#define getpwuid_r fixture_getpwuid_r
#include "carbon_addons_host_text.c"
#undef getpwuid_r
static void alias_confirm(Cpu *c){
 /* Model the FE callback boundary. Use the native text read and empty
    comparison, then the profile-name write called at 005CD3DB. */
 Cpu guest=*c;
 guest.ecx=TEXT_HOST;
 M32(guest.esp)=0;
 f_00590FC0(&guest);
 uint32_t name=guest.eax;
 guest.esp-=12;M32(guest.esp)=0;M32(guest.esp+4)=name;M32(guest.esp+8)=EMPTY_STRING;
 f_00471330(&guest);
 if(!guest.eax)return;
 guest.esp-=8;M32(guest.esp)=0;M32(guest.esp+4)=name;guest.ecx=PROFILE;
 f_0049B1B0(&guest);
 ++career_creations;
 Cpu text=*c;text.ecx=TEXT_HOST;
 call_guest(&text,0x005A00B0u,0,NULL);
}
static const char *career_alias(void){return (char *)G+PROFILE+0x10;}
static Cpu cpu(void){return (Cpu){.esp=0x800000,.cw=0x37f};}
static void pass(void){Cpu c=cpu();osk_pass(&c);}
static void original_begin(Cpu *c){(void)c;M32(TEXT_HOST+0x27C)=0x100000;}
static void begin(unsigned type,unsigned limit,const char *initial){
 M32(0x100000)=!*initial;M32(0x100004)=type;M32(0x100008)=TEXT_HOST+4;M32(0x10000C)=156;M32(0x100010)=limit;M32(0x100018)=0;
 unsigned n=0;do{M16(TEXT_HOST+4+2*n)=initial[n];}while(initial[n++]);M32(0x10001C)=n-1;
 M32(TEXT_HOST)=0x120000;M32(0x120000)=0x570250;M32(TEXT_HOST+0x280)=31;
 Cpu c=cpu();c.ecx=TEXT_HOST;carbon_addons_host_text_begin(&c,original_begin);pass();
}
static void event(int action,unsigned ch){osk_queue(osk_capture()->generation,action,ch);pass();}
static void text(const char *expected){CHECK(osk_capture()->active);CHECK(osk_capture()->length==strlen(expected));CHECK(!strcmp(osk_capture()->text,expected));}
static void button(unsigned mask){osk_pad(0,mask,0,0,0,0,0,0,1,1);pass();}
int main(int argc,char **argv){
 G=calloc(1,0x1000000);CHECK(G!=NULL);M32(0xA97A78)=0x200000;M32(0x200000)=0x210000;M32(0x210000+0xE0)=0x220000;M32(0x220004)=0;
 if(argc>1){
  M32(0xA97B14)=0x250000;M32(0x25000C)=0x240000;
  M32(0x220020)=1;M32(0x22008C)=0x230000;
  if(!strcmp(argv[1],"empty-alias")){
   M32(0xA97BD8)=0x260000;
   M32(0x260004)=0x1b;
   button(0);begin(5,15,"");
   text("AB1234567890123");CHECK(M32(0x10001C)==15 && M8(0x100000)==1);
   button(0);button(1);
   printf("empty alias A: career creations=%u active=%d FE messages=%d alias=%s\n",
          career_creations,osk_capture()->active,alias_messages,career_alias());
   CHECK(career_creations==1 && !osk_capture()->active && alias_messages==2);
   CHECK(!strcmp(career_alias(),"AB1234567890123") && refreshes==1);
   unsigned before=career_creations;
   button(0);begin(5,15,"");
   event(OSK_TYPE,'C');event(OSK_TYPE,'A');event(OSK_TYPE,'R');
   text("CAR");button(0);button(1);
   CHECK(career_creations==before+1 && !strcmp(career_alias(),"CAR"));
   button(0);begin(5,15,"Existing");
   CHECK(!strcmp(career_alias(),"CAR"));
   text("Existing");button(0);button(1);
   CHECK(career_creations==before+2 && !strcmp(career_alias(),"Existing"));
   button(0);account_name="._-";begin(5,15,"");text("PLAYER");
   button(0);account_name=NULL;begin(5,15,"");text("PLAYER");
   button(0);M32(0x260004)=0x1c;begin(5,15,"");text("");
   free(G);return failures?1:0;
  }
  if(!strcmp(argv[1],"alias-close")){
   M32(0xA97BD8)=0x260000;M32(0x260004)=0x1b;
   button(0);begin(5,15,"");text("AB1234567890123");button(0);button(8);
   int closed=!osk_capture()->active,draft=M32(0x10001C),field=M32(TEXT_HOST+0x27C);
   button(0);
   int back_seen=!osk_pad(0,8,0,0,0,0,0,0,1,1);pass();
   button(0);
   int taken=osk_pad(0,1,0,0,0,0,0,0,1,1);pass();
   int reopened=osk_capture()->active;
   printf("alias close: cancel=%d closed=%d field=%x draft=%d back to game=%d A taken=%d reopened=%d accept=%d FE messages=%d\n",
          cancelled,closed,field,draft,back_seen,taken,reopened,accepted,alias_messages);
   CHECK(cancelled==0 && closed && field==0x100000 && draft==15 && back_seen && taken && reopened);
   CHECK(accepted==0 && alias_messages==0);
   text("AB1234567890123");
   button(0);button(8);button(0);begin(5,15,"");text("AB1234567890123");
   free(G);return failures?1:0;
  }
  button(0);begin(5,7,"CAR");button(0);button(1);
  printf("alias A: accept=%d active=%d length=%u FE messages=%d\n",accepted,osk_capture()->active,osk_capture()->length,alias_messages);
  CHECK(accepted==1 && !osk_capture()->active && osk_capture()->length==3 && alias_messages==2);
  button(0);begin(5,7,"CAR");button(0);button(4);text("CAR1");
  button(0);pad_layout=CARBON_LAYOUT_PC;begin(5,7,"CAR");button(0);button(1);text("CAR1");
  button(0);pad_layout=CARBON_LAYOUT_XBOX;begin(5,7,"CAR");
  physical_input=0;button(0);button(1);
  printf("first A after keyboard: accept=%d active=%d\n",accepted,osk_capture()->active);
  CHECK(accepted==2 && !osk_capture()->active && osk_capture()->length==3 && alias_messages==4);
  free(G);return failures?1:0;
 }
 osk_pad(0,0,0,0,0,0,0,0,1,0);begin(6,7,"");CHECK(osk_visible());
 for(const char *p="padtestextra";*p;p++)event(OSK_TYPE,*p);text("PADTEST");
 event(OSK_DELETE,0);text("PADTES");event(OSK_TYPE,'@');text("PADTES");
 event(OSK_TYPE,'T');text("PADTEST");event(OSK_ACCEPT,0);CHECK(accepted==1 && !osk_capture()->active);
 begin(4,20,"a@b");text("a@b");CHECK(osk_capture()->allowed['@']);CHECK(!osk_capture()->allowed['!']);
 uint64_t old=osk_capture()->generation;begin(6,20,"NEXT");osk_queue(old,OSK_TYPE,'Z');pass();text("NEXT");
 event(OSK_CANCEL,0);CHECK(cancelled==1 && !osk_capture()->active);
 begin(2,20,"secret");text("******");event(OSK_CANCEL,0);CHECK(cancelled==2);
 begin(6,20,"ABCDEF");M32(0x10001C)=2;pass();text("ABCDEF");event(OSK_CLEAR,0);text("");
 begin(6,20,"OWNER");int owner=osk_capture()->owner;
 osk_pad(1,1,0,0,0,0,0,0,1,1);pass();CHECK(osk_capture()->owner==owner);text("OWNER");
 begin(6,20,"FOCUS");physical_input=0;event(OSK_TYPE,'X');physical_input=1;pass();text("FOCUS");
 printf("native text: %d checks, %d failures; accept=%d cancel=%d\n",checks,failures,accepted,cancelled);free(G);return failures?1:0;
}
'''

def main():
    functions={}
    for p in (ROOT/'recomp/out/carbon').glob('NFSC_*.c'):
        text=p.read_text()
        for name in FUNCTIONS:
            found=re.search(r'void f_'+name+r'\(Cpu \*restrict c\) \{.*?\n\}',text,re.S)
            if found:functions[name]=found[0]
    if set(functions)!=set(FUNCTIONS):print('SKIP: translated Carbon functions missing');return 3
    assert all('untranslated(' not in s for s in functions.values())
    with tempfile.TemporaryDirectory(prefix='private-addons-text-') as td:
        d=Path(td);(d/'native.inc').write_text('\n'.join(functions[n] for n in FUNCTIONS))
        adapter=(PRIVATE/'carbon_addons_host_text.c').read_text()
        variants = {
            'good': adapter,
            'original-no-bridge': adapter.replace('if (!field || carbon_addons_host_text_hidden()) return 0;', 'if (1) return 0;'),
            'stale-generation': adapter.replace('carbon_addons_host_text_restart();', '(void)0;').replace('++text_epoch;', '(void)0;'),
            'ownership': adapter,
            'main-alias-buttons': adapter,
            'field-only': adapter.replace('if (action == OSK_ACCEPT && M32(target + 4) == TEXT_ALIAS)', 'if (0)'),
            'cancel-native': adapter.replace('hidden_field = target;', 'hidden_field = 0;'),
            'no-alias-seed': adapter.replace('if (text_host) seed_alias(c);', '(void)text_host;'),
        }
        alias_runs = ('good', 'main-alias-buttons', 'field-only')
        assert variants['field-only'] != adapter
        assert variants['no-alias-seed'] != adapter
        assert variants['cancel-native'] != adapter and variants['original-no-bridge'] != adapter
        for name,code in variants.items():
            bridge=(RT/'onscreen_keyboard.c').read_text()
            if name=='ownership':bridge=bridge.replace('        next.owner = game.owner;', '        (void)game.owner;')
            if name=='main-alias-buttons':
                assert sha256((MAIN_TYPE+'\n'+MAIN_ACCEPT).encode()).hexdigest() == MAIN_BUTTONS_SHA
                bridge=bridge.replace('            if (edge & type_button) osk_choose();',MAIN_TYPE)
                bridge=bridge.replace('            if (edge & accept_button) osk_queue(s->generation, OSK_ACCEPT, 0);',MAIN_ACCEPT)
            (d/'onscreen_keyboard.c').write_text(bridge)
            (d/'carbon_addons_host_text.c').write_text(code);src=d/'text.c';src.write_text(HARNESS);exe=d/'text'
            build=subprocess.run(['clang','-O1','-g','-fsanitize=address,undefined','-DNFS_GAME=2','-I'+str(d),'-I'+str(PRIVATE),'-I'+str(RT),'-I'+str(ROOT/'recomp'),'-I'+str(ROOT/'recomp/out/carbon'),str(src),str(RT/'text_fit.c'),'-o',str(exe)],capture_output=True,text=True)
            assert not build.returncode,build.stderr[-3000:]
            run=subprocess.run([str(exe)],capture_output=True,text=True,timeout=30);print(name+': '+run.stdout.strip(),flush=True)
            assert run.returncode==(0 if name in (*alias_runs, 'no-alias-seed', 'cancel-native') else 1),run.stderr[-2500:]
            if name in ('good', 'no-alias-seed'):
                empty = subprocess.run([str(exe),'empty-alias'],capture_output=True,text=True,timeout=30)
                print(empty.stdout.strip(),flush=True)
                if name=='good':
                    assert empty.returncode==0,empty.stderr[-2500:]
                    assert 'career creations=1 active=0 FE messages=2 alias=AB1234567890123' in empty.stdout
                else:
                    assert empty.returncode==1,empty.stderr[-2500:]
                    assert 'career creations=0 active=1 FE messages=2 alias=' in empty.stdout
            if name in ('good', 'cancel-native'):
                close=subprocess.run([str(exe),'alias-close'],capture_output=True,text=True,timeout=30)
                print(close.stdout.strip(),flush=True)
                if name=='good':
                    assert close.returncode==0 and 'cancel=0 closed=1 field=100000 draft=15 back to game=1 A taken=1 reopened=1 accept=0 FE messages=0' in close.stdout,close.stderr[-2500:]
                else:
                    assert close.returncode==1,close.stderr[-2500:]
            if name in alias_runs:
                alias=subprocess.run([str(exe),'alias'],capture_output=True,text=True,timeout=30)
                print(alias.stdout.strip(),flush=True)
                if name=='good':
                    assert alias.returncode==0 and 'accept=1 active=0 length=3 FE messages=2' in alias.stdout,alias.stderr[-2500:]
                elif name=='main-alias-buttons':
                    assert alias.returncode==1 and 'accept=0 active=1 length=4 FE messages=0' in alias.stdout,alias.stderr[-2500:]
                else:
                    assert alias.returncode==1 and 'accept=1 active=0 length=3 FE messages=0' in alias.stdout,alias.stderr[-2500:]
    print('PRIVATE ADDONS TEXT PASS');return 0
if __name__=='__main__':sys.exit(main())
