"""Production Metal lamp pass: flat depth plane, white lamp 8 m above it.

Number: luma gain beneath the lamp minus gain 30 m away, >=8 code values.
Broken control: emission shifted 40 m sideways, must give <2 code values.
Measured numbers: 1x and 4x local gain 29.000000; shifted control -6.000000. This is a fixture,
not presented-frame game proof. Faint flare glow (receiver mask 250, alpha 2%): gain 28 (1x and 4x)
(>= local gain - 2); the pinned binary cut (mask < .999 gets no light, which drew hard-edged
flare quads into the lamp pools) gives 0, rejected (exit 1).
not presented-frame game proof. Authored colour: adapted xy (.290067899,.313228432),
no-adaptation dxy .004602300 (rejected at .003). No Metal or private image: exit 3.
Warm option (NFS_CARBON_LAMP_WARM=on, Neutral D65 only): declared 2700 K source reaches
xy (.432855,.395925), dxy .000000 (limit .003), authored Y kept; the broken control without the
15% D65 mix gives dxy .030285 (rejected). Warm locality 28.6572 / shifted -6.2716 (1x and 4x).
At 150 m the old cull gives 0 against stock's 1. Reach samples at
150/175/195/200 m now match stock: 1/.9375/.1975/0.
At noon the tunnel fixture gains 9.1324 code values (1x and 4x);
the ordinary street record control gains 0.
MW BGRA8 overlap on a 153/255 surface: 255/255 clipped to 246/255.
MW mask edge, shaded/nearby: 6/89 with the old coverage to 97/96.
Disjoint tile: the full loop tests 24 lamps, the tiled loop tests 0.
Carbon tiled vs full loop at 1x and 4x: 0 changed and 0 missing pixels.
Dropping the first tiled lamp changes and darkens 11,800 pixels at 1x (exit 1).
"""
from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / 'recomp/private_runtime'


def shader(source, name):
    body = source.split('static const char *' + name + ' =', 1)[1].split(';\n', 1)[0]
    return ''.join(ast.literal_eval(m[0]) for m in re.finditer(r'"(?:[^"\\]|\\.)*"', body))


HARNESS = r'''
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <CommonCrypto/CommonDigest.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
static uint8_t guest[0xc00000];
#define M32(a) (*(uint32_t *)(guest+(a)))
#define M8(a) (*(uint8_t *)(guest+(a)))
#define MF32(a) (*(float *)(guest+(a)))
static id<MTLDevice> mtl;
static id<MTLCommandBuffer> cmd;
static int diag_on,gpt_on,lookups,drop_tile_light;
static const char *diag_dir="/tmp",*variant="";
static int proof_due;
int postfx_look_listed(const char *v){return proof_due;}
int postfx_look_variant(const char *v){return !strcmp(v,variant);}
int render_gbuffer_on, render_gbuffer_compact;
int rt_bounce_enabled(void){return 0;}
id<MTLTexture> render_gbuffer_for_scene(id<MTLTexture> color,id<MTLTexture> depth){return nil;}
void render_gbuffer_capture_scene(id<MTLTexture> surface,id<MTLTexture> depth,id<MTLTexture> samples,
                                  const uint32_t rect[4],const float projection[4],id<MTLTexture> scene){}
void render_gbuffer_capture_roadmask(void){}
#define diag_event(...) ((void)0)
#define gpt_render(...) ((void)0)
#define gpt_name(...) ((void)0)
uint64_t diag_current_frame(void){return 0;}
static int diag_shot_due(uint64_t n){return proof_due;}
static float lamp_level=1;
float carbon_dn_lamps_level(void){return lamp_level;}
float carbon_daynight_night(void){return 1;}
typedef struct {id<MTLTexture> tex,ms;int stale;} RenderTex;
static RenderTex world,depth;
static id<MTLTexture> mask;
static RenderTex *carbon_hdr_rt(uint32_t h){++lookups;return h==1?&world:h==2?&depth:NULL;}
static void end_pass(void){}
static void ensure_cmd(void){}
static void msaa_resolve(RenderTex *r){}
static id<MTLTexture> carbon_ao_receiver(id<MTLTexture> z){return mask;}
static id<MTLLibrary> pipeline_library_source(NSString *s,const char *label,NSError **error){
 if(drop_tile_light)s=[s stringByReplacingOccurrencesOfString:@"uint candidates=tiles[tile.y*c.tile_grid.z+tile.x];"
    withString:@"uint candidates=tiles[tile.y*c.tile_grid.z+tile.x]&~1u;"];
 return [mtl newLibraryWithSource:s options:nil error:error];
}
static id<MTLRenderPipelineState> pipeline_build(MTLRenderPipelineDescriptor *d,const char *label,NSError **error){
 NSError *e=nil;id<MTLRenderPipelineState> p=[mtl newRenderPipelineStateWithDescriptor:d error:&e];
 if(!p){fprintf(stderr,"pipeline: %s\n",e.localizedDescription.UTF8String);exit(1);}return p;
}
// Broken control source: the same Planckian white without the 15% D65 mix.
static void planck_white_unadapted(float t,float out[3]){
 float inv=1/t,inv2=inv*inv,inv3=inv2*inv;
 float x=t<=4000?-0.2661239e9f*inv3-0.2343589e6f*inv2+0.8776956e3f*inv+0.179910f:-3.0258469e9f*inv3+2.1070379e6f*inv2+0.2226347e3f*inv+0.240390f;
 float y=t<=4000?-0.9549476f*x*x*x-1.37418593f*x*x+2.09137015f*x-0.16748867f:3.0817580f*x*x*x-5.87338670f*x*x+3.75112997f*x-0.37001483f;
 float X=x/y,Z=(1-x-y)/y;
 out[0]=3.2404542f*X-1.5371385f-0.4985314f*Z;out[1]=-0.9692660f*X+1.8760108f+0.0415560f*Z;out[2]=0.0556434f*X-0.2040259f+1.0572252f*Z;
 float s=1/(.2126f*out[0]+.7152f*out[1]+.0722f*out[2]);for(int i=0;i<3;i++)out[i]*=s;
}
SHADERS
static const char *render_contact_source(int n){return contact;}
PRODUCTION
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAIL %s\n",#x);return 1;}}while(0)
static id<MTLTexture> texture(MTLPixelFormat format,unsigned samples){
 MTLTextureDescriptor *d=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:256 height:128 mipmapped:NO];
 d.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead;d.storageMode=MTLStorageModeShared;
 if(samples>1){d.textureType=MTLTextureType2DMultisample;d.sampleCount=samples;d.storageMode=MTLStorageModePrivate;}
 return [mtl newTextureWithDescriptor:d];
}
static void clear_targets(void){
 MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];
 rp.colorAttachments[0].texture=world.ms?:world.tex;rp.colorAttachments[0].loadAction=MTLLoadActionClear;rp.colorAttachments[0].storeAction=MTLStoreActionStore;rp.colorAttachments[0].clearColor=MTLClearColorMake(.25,.25,.25,.37);
 [[cmd renderCommandEncoderWithDescriptor:rp] endEncoding];
 rp=[MTLRenderPassDescriptor renderPassDescriptor];rp.depthAttachment.texture=depth.tex;rp.depthAttachment.loadAction=MTLLoadActionClear;rp.depthAttachment.storeAction=MTLStoreActionStore;
 rp.depthAttachment.clearDepth=(10000.0-10000.0/16.0)/9999.0;
 [[cmd renderCommandEncoderWithDescriptor:rp] endEncoding];
}
static unsigned char pixels[256*128*4];
static void read_pixels(void){
 if(world.ms){MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];rp.colorAttachments[0].texture=world.ms;rp.colorAttachments[0].resolveTexture=world.tex;rp.colorAttachments[0].loadAction=MTLLoadActionLoad;rp.colorAttachments[0].storeAction=MTLStoreActionMultisampleResolve;[[cmd renderCommandEncoderWithDescriptor:rp] endEncoding];}
 [cmd commit];[cmd waitUntilCompleted];if(cmd.status!=MTLCommandBufferStatusCompleted)exit(1);
 [world.tex getBytes:pixels bytesPerRow:256*4 fromRegion:MTLRegionMake2D(0,0,256,128) mipmapLevel:0];
}
static double luma(unsigned x){unsigned char *p=pixels+4*(64*256+x);return .2126*p[0]+.7152*p[1]+.0722*p[2];}
static void frame_digest(unsigned samples){
 unsigned char hash[CC_SHA256_DIGEST_LENGTH];
 CC_SHA256(pixels,sizeof pixels,hash);
 printf("Carbon samples=%u RGBA SHA-256 ",samples);
 for(unsigned i=0;i<sizeof hash;i++)printf("%02x",hash[i]);
 putchar('\n');
}
int main(int argc,char **argv){@autoreleasepool{
 if(argc>1)diag_dir=argv[1];
 drop_tile_light=argc>2 && !strcmp(argv[2],"--drop-tile-light");
 mtl=MTLCreateSystemDefaultDevice();if(!mtl)return 3;
 id<MTLCommandQueue> queue=[mtl newCommandQueue];
 setenv("NFS_CARBON_LAMPLIGHT","off",1);carbon_lamplight_init();CHECK(!carbon_lamplight_on);carbon_lamplight_apply();CHECK(!lookups&&!lamp_pool_library[0]&&!lamp_pool_library[1]&&!lamp_pool_library[2]&&!carbon_lamps);
 M32(0xA99BBC)=6;M32(0xAB04F4)=1;M32(0xAB04F8)=2;M32(0xB4AF90)=0x3000;
 for(unsigned i=0;i<4;i++)MF32(0x3000+20*i)=1;
 MF32(0x3040)=1.0f/3;MF32(0x3054)=1;MF32(0x3068)=10000.0f/9999;MF32(0x3078)=-10000.0f/9999;
 M32(0xB479D4)=0x1000;M32(0x1000)=0xB479D4;M32(0x1018)=0x2000;M32(0x101c)=1;
 M8(0x2004)=2;M8(0x2007)=1;M32(0x200c)=0xffffff;MF32(0x2018)=8;MF32(0x201c)=25;MF32(0x2030)=10;strcpy((char *)guest+0x203e,"Street_Fixture");
 unsetenv("NFS_CARBON_LAMPLIGHT");carbon_lamplight_init();CHECK(carbon_lamplight_on);
 // The warm option acts only under Neutral D65 (this process has no lighting profile).
 setenv("NFS_CARBON_LAMP_WARM","on",1);carbon_lamplight_init();CHECK(!carbon_lamplight_warm);unsetenv("NFS_CARBON_LAMP_WARM");
 lamp_level=0;carbon_lamplight_apply();CHECK(!lookups);lamp_level=1;
 mask=texture(MTLPixelFormatR8Unorm,1);unsigned char coverage[256*128];memset(coverage,255,sizeof coverage);[mask replaceRegion:MTLRegionMake2D(0,0,256,128) mipmapLevel:0 withBytes:coverage bytesPerRow:256];
 LampPoolParams grid={.proj={3,1,1,10000}};
 uint32_t viewport[4]={7,9,256,128},tiles[CARBON_LAMP_MAX_TILES];
 for(unsigned j=0;j<LAMP_POOL_CAPACITY;++j){
  grid.lamps[j].position[2]=16;grid.lamps[j].position[3]=.25;
 }
 CHECK(carbon_lamplight_tiles(&grid,viewport,LAMP_POOL_CAPACITY,tiles)==8);
 CHECK(grid.tile_grid[0]==7 && grid.tile_grid[1]==9 && grid.tile_grid[2]==4);
 unsigned disjoint=__builtin_popcount(tiles[0]);
 printf("Carbon disjoint tile candidates=%u/24\n",disjoint);CHECK(disjoint==0);
 CHECK(tiles[1]==0xffffff && tiles[2]==0xffffff && tiles[5]==0xffffff && tiles[6]==0xffffff);
 for(unsigned samples=1;samples<=4;samples*=4){
  if(![mtl supportsTextureSampleCount:samples])continue;
  world.tex=texture(MTLPixelFormatRGBA8Unorm,1);world.ms=samples>1?texture(MTLPixelFormatRGBA8Unorm,samples):nil;depth.tex=texture(MTLPixelFormatDepth32Float,1);
  double base[2];carbon_lamplight_on=0;cmd=[queue commandBuffer];clear_targets();carbon_lamplight_apply();read_pixels();base[0]=luma(128);base[1]=luma(208);
  double measured[2];
  for(int shifted=0;shifted<2;shifted++){
   carbon_lamplight_on=1;carbon_lamplight_shift=shifted;cmd=[queue commandBuffer];clear_targets();carbon_lamplight_apply();read_pixels();
   measured[shifted]=(luma(128)-base[0])-(luma(208)-base[1]);
   CHECK(pixels[4*(64*256+128)+3]==94);
   if(!shifted){
    frame_digest(samples);
    unsigned char tiled_pixels[sizeof pixels];memcpy(tiled_pixels,pixels,sizeof pixels);
    diag_on=1;setenv("BOOT_DIAG_LAMPLIGHT_TILES","reference",1);carbon_lamplight_init();
    cmd=[queue commandBuffer];clear_targets();carbon_lamplight_apply();read_pixels();
    unsigned changed=0,missing=0;
    for(unsigned at=0;at<sizeof pixels;at+=4){
     changed+=memcmp(pixels+at,tiled_pixels+at,4)!=0;
     missing+=pixels[at]>tiled_pixels[at] || pixels[at+1]>tiled_pixels[at+1] || pixels[at+2]>tiled_pixels[at+2];
    }
    printf("Carbon samples=%u tiles changed=%u missing=%u\n",samples,changed,missing);
    CHECK(!missing && !changed);
    diag_on=0;unsetenv("BOOT_DIAG_LAMPLIGHT_TILES");carbon_lamplight_init();
   }
  }
  printf("samples=%u local_gain=%.6f shifted_control=%.6f\n",samples,measured[0],measured[1]);CHECK(measured[0]>=8);CHECK(measured[1]<2);
  carbon_lamplight_warm=1;carbon_lamps_signature=0;
  for(int shifted=0;shifted<2;shifted++){
   carbon_lamplight_shift=shifted;cmd=[queue commandBuffer];clear_targets();carbon_lamplight_apply();read_pixels();
   measured[shifted]=(luma(128)-base[0])-(luma(208)-base[1]);
  }
  printf("samples=%u warm_local_gain=%.6f warm_shifted_control=%.6f\n",samples,measured[0],measured[1]);CHECK(measured[0]>=8);CHECK(measured[1]<2);
  carbon_lamplight_warm=0;carbon_lamplight_shift=0;carbon_lamps_signature=0;
  memset(coverage,0,sizeof coverage);[mask replaceRegion:MTLRegionMake2D(0,0,256,128) mipmapLevel:0 withBytes:coverage bytesPerRow:256];
  cmd=[queue commandBuffer];clear_targets();carbon_lamplight_shift=0;carbon_lamplight_apply();read_pixels();CHECK(luma(128)==base[0]);
  /* A flare's faint glow tail (alpha 2%, receiver mask 250) keeps the light it leaves. */
  memset(coverage,250,sizeof coverage);[mask replaceRegion:MTLRegionMake2D(0,0,256,128) mipmapLevel:0 withBytes:coverage bytesPerRow:256];
  cmd=[queue commandBuffer];clear_targets();carbon_lamplight_apply();read_pixels();
  double faint=(luma(128)-base[0])-(luma(208)-base[1]);printf("samples=%u faint_glow_gain=%.6f\n",samples,faint);CHECK(faint>=measured[0]-2);
  memset(coverage,255,sizeof coverage);[mask replaceRegion:MTLRegionMake2D(0,0,256,128) mipmapLevel:0 withBytes:coverage bytesPerRow:256];
  lamp_level=0;
  cmd=[queue commandBuffer];clear_targets();carbon_lamplight_apply();read_pixels();
  double day_control=luma(128)-base[0];CHECK(day_control==0);
  strcpy((char *)guest+0x203e,"x360_tunnel_fixture");
  M32(0x200c)=222|(249<<8)|(255<<16);MF32(0x201c)=10;MF32(0x202c)=10;
  carbon_lamps_signature=0;
  cmd=[queue commandBuffer];clear_targets();carbon_lamplight_apply();read_pixels();
  double tunnel=luma(128)-base[0];
  printf("samples=%u tunnel_day_gain=%.6f street_day_control=%.6f\n",samples,tunnel,day_control);
  CHECK(tunnel>=4&&luma(208)==base[1]);
  strcpy((char *)guest+0x203e,"Street_Fixture");
  M32(0x200c)=0xffffff;MF32(0x201c)=25;carbon_lamps_signature=0;lamp_level=1;
 }
 // Authored linear record; independent double-precision XYZ reference.
 M32(0x200c)=158|(204<<8)|(240<<16);carbon_lamps_signature=0;
 LampPoolParams colour={0};unsigned colour_overflow=0;
 CHECK(carbon_lamplight_select(0x3000,1,&colour,&colour_overflow)==1);
 float near_red=colour.lamps[0].rgb[0];
 MF32(0x3038)=-8;
 static const float distances[]={150,175,195,200}, stock_fade[]={1,.9375f,.1975f,0};
 for(unsigned i=0;i<4;i++){
  MF32(0x3030)=-distances[i];
  unsigned selected=carbon_lamplight_select(0x3000,1,&colour,&colour_overflow);
  float fade=selected?colour.lamps[0].rgb[0]/near_red:0;
  printf("LAMP reach %.0f m: %.4f (stock %.4f)\n",distances[i],fade,stock_fade[i]);
  CHECK(selected==(stock_fade[i]>0)&&fabsf(fade-stock_fade[i])<.00001f);
 }
 MF32(0x3030)=MF32(0x3038)=0;
 CHECK(carbon_lamplight_select(0x3000,1,&colour,&colour_overflow)==1);
 double authored[]={158.0/255,204.0/255,240.0/255};
 double Y=.2126*authored[0]+.7152*authored[1]+.0722*authored[2];
 double X=.4124564*authored[0]+.3575761*authored[1]+.1804375*authored[2];
 double Z=.0193339*authored[0]+.1191920*authored[1]+.9503041*authored[2];
 double ax=.85*X+.15*.95047*Y,az=.85*Z+.15*1.08883*Y;
 double expected[]={ax/(ax+Y+az),Y/(ax+Y+az)};
 float *rgb=colour.lamps[0].rgb;
 double x=.4124564*rgb[0]+.3575761*rgb[1]+.1804375*rgb[2];
 double y=.2126729*rgb[0]+.7151522*rgb[1]+.0721750*rgb[2];
 double z=.0193339*rgb[0]+.1191920*rgb[1]+.9503041*rgb[2];
 double dxy=hypot(x/(x+y+z)-expected[0],y/(x+y+z)-expected[1]);
 double sy=.2126729*authored[0]+.7151522*authored[1]+.0721750*authored[2];
 double broken=hypot(X/(X+sy+Z)-expected[0],sy/(X+sy+Z)-expected[1]);
 printf("authored 158/204/240 adapted_linear=%.9f,%.9f,%.9f xy=%.9f,%.9f dxy=%.9f no_adaptation_dxy=%.9f\n",rgb[0],rgb[1],rgb[2],x/(x+y+z),y/(x+y+z),dxy,broken);
 CHECK(dxy<.003 && broken>.003);CHECK(fabs(lighting_colour_luminance(rgb)-Y)<1e-6);
 // Warm option: declared 2700 K source after the 15% D65 mix; reference xy from the design.
 carbon_lamplight_warm=1;carbon_lamps_signature=0;
 CHECK(carbon_lamplight_select(0x3000,1,&colour,&colour_overflow)==1);
 x=.4124564*rgb[0]+.3575761*rgb[1]+.1804375*rgb[2];
 y=.2126729*rgb[0]+.7151522*rgb[1]+.0721750*rgb[2];
 z=.0193339*rgb[0]+.1191920*rgb[1]+.9503041*rgb[2];
 double warm_dxy=hypot(x/(x+y+z)-.432855,y/(x+y+z)-.395925);
 printf("warm 2700 K linear=%.6f,%.6f,%.6f xy=%.6f,%.6f dxy=%.6f Y=%.6f authored_Y=%.6f\n",rgb[0],rgb[1],rgb[2],x/(x+y+z),y/(x+y+z),warm_dxy,lighting_colour_luminance(rgb),Y);
 CHECK(warm_dxy<.003);CHECK(fabs(lighting_colour_luminance(rgb)-Y)<1e-5);
 carbon_lamplight_warm=0;carbon_lamps_signature=0;
 diag_on=1;variant="lamplightoff";lookups=0;carbon_lamplight_apply();CHECK(!lookups);
 variant="lamplightshift";CHECK(carbon_lamplight_select(0x3000,1,&colour,&colour_overflow)==1);CHECK(colour.lamps[0].position[0]==40);
 diag_on=0;CHECK(carbon_lamplight_select(0x3000,1,&colour,&colour_overflow)==1);CHECK(colour.lamps[0].position[0]==0);variant="";
 // A changed pack count invalidates the cache; keep exactly the closest 24.
 M32(0x101c)=32;
 for(unsigned i=0;i<32;i++){uint32_t r=0x2000+96*i;memset(guest+r,0,96);M8(r+4)=2;M8(r+7)=1;M32(r+0xc)=0xffffff;MF32(r+0x10)=i;MF32(r+0x18)=8;MF32(r+0x1c)=25;MF32(r+0x30)=10;strcpy((char *)guest+r+0x3e,"STREET_fixture");}
 M8(0x2000+96*30+7)=0;MF32(0x2000+96*31+0x1c)=NAN;
 LampPoolParams selection={0};unsigned overflow=0;carbon_lamplight_shift=0;
 CHECK(carbon_lamplight_select(0x3000,1,&selection,&overflow)==24);CHECK(overflow==6&&carbon_lamps_count==30);
 CHECK(selection.lamps[0].position[0]==0&&selection.lamps[23].position[0]==23);
 // Real sidecar blit must accept the production half-size receiver mask.
 MTLTextureDescriptor *md=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR8Unorm width:128 height:64 mipmapped:NO];
 md.usage=MTLTextureUsageShaderRead;md.storageMode=MTLStorageModeShared;mask=[mtl newTextureWithDescriptor:md];
 unsigned char half[128*64];memset(half,255,sizeof half);[mask replaceRegion:MTLRegionMake2D(0,0,128,64) mipmapLevel:0 withBytes:half bytesPerRow:128];
 diag_on=1;proof_due=1;cmd=[queue commandBuffer];clear_targets();carbon_lamplight_apply();read_pixels();
 char proof_path[1024];snprintf(proof_path,sizeof proof_path,"%s/lamplight_00001.lmp",diag_dir);
 FILE *proof_file=fopen(proof_path,"rb");CHECK(proof_file);fseek(proof_file,0,SEEK_END);
 CHECK(ftell(proof_file)==100+36*30+5*256*128);fseek(proof_file,100+36*30+4*256*128,SEEK_SET);
 for(unsigned i=0;i<256*128;i++)CHECK(fgetc(proof_file)==255);fclose(proof_file);proof_due=0;diag_on=0;
 printf("PASS sidecar depth plus half-size receiver mask expanded at nearest samples\n");
 M32(0xB479D4)=0xB479D4;CHECK(carbon_lamplight_select(0x3000,1,&selection,&overflow)==0&&carbon_lamps_count==0);
 printf("PASS production lamp pass, Off no lookup/allocation, day level zero, protected receiver, RGB-only blending\n");return 0;
}}
'''


def mw_pool_fixture(path, shaders, shared):
    # A normalized scene target used to limit multiplicative source RGB to
    # one. Exercise the MW tile read on the same Metal pass and format.
    prelude = HARNESS.split('// Broken control source:', 1)[0]
    prefix = prelude + shaders + '\n#define NFS_GAME 1\n#define NFS_GAME_MW 1\n#define NFS_GAME_PRIVATE 2\n'
    prefix += 'static const char *render_contact_source(int reference) { return contact; }\n'
    mw = (ROOT / 'runtime/lamp_pools.m').read_text()
    receiver_start = mw.index('static id<MTLTexture> receiver_mask(')
    receiver = mw[receiver_start:mw.index('\n}', receiver_start)+3]
    prefix += '''
static id<MTLTexture> full_receiver, legacy_receiver;
static id<MTLTexture> render_ssao_coverage(id<MTLTexture> depth, int full_view) {
    (void)depth; (void)full_view; return legacy_receiver;
}
'''
    prefix += receiver
    body = r'''
#include <assert.h>
int main(int argc, char **argv) { @autoreleasepool {
    mtl = MTLCreateSystemDefaultDevice();
    if (!mtl) return 3;
    id<MTLCommandQueue> queue = [mtl newCommandQueue];
    int bright=argc>1 && !strcmp(argv[1],"bright");
    int wedge=argc>1 && !strcmp(argv[1],"wedge");
    int legacy=argc>2;
    const unsigned width=128, height=64;
    MTLTextureDescriptor *target = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                     width:width height:height mipmapped:NO];
    target.usage = MTLTextureUsageRenderTarget;
    target.storageMode = MTLStorageModeShared;
    id<MTLTexture> scene = [mtl newTextureWithDescriptor:target];
    target.pixelFormat = MTLPixelFormatDepth32Float;
    target.usage |= MTLTextureUsageShaderRead;
    target.storageMode = MTLStorageModePrivate;
    id<MTLTexture> z = [mtl newTextureWithDescriptor:target];
    target.pixelFormat = MTLPixelFormatR8Unorm;
    target.usage = MTLTextureUsageShaderRead;
    target.storageMode = MTLStorageModeShared;
    id<MTLTexture> cover = [mtl newTextureWithDescriptor:target];
    uint8_t white[width*height];
    memset(white, 255, sizeof white);
    if(wedge)for(unsigned y=0;y<height;++y)memset(white+y*width+56,0,11);
    [cover replaceRegion:MTLRegionMake2D(0,0,width,height) mipmapLevel:0 withBytes:white bytesPerRow:width];
    legacy_receiver=cover;
    cmd = [queue commandBuffer];
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture=scene;
    rp.colorAttachments[0].loadAction=MTLLoadActionClear;
    rp.colorAttachments[0].storeAction=MTLStoreActionStore;
    float background=bright?.60f:6.f/255;
    rp.colorAttachments[0].clearColor=MTLClearColorMake(background,background,background,1);
    rp.depthAttachment.texture=z;
    rp.depthAttachment.loadAction=MTLLoadActionClear;
    rp.depthAttachment.storeAction=MTLStoreActionStore;
    rp.depthAttachment.clearDepth=(1-.5/20)/(1-.5/500);
    id<MTLRenderCommandEncoder> e = [cmd renderCommandEncoderWithDescriptor:rp];
    [e endEncoding];
    LampPoolParams k = {0};
    memcpy(k.proj, (float[]){1,1,.5,500}, sizeof k.proj);
    memcpy(k.size, (float[]){1.f/width,1.f/height,0,0}, sizeof k.size);
    memcpy(k.rect, (float[]){0,0,1,1}, sizeof k.rect);
    memcpy(k.bounds, (float[]){.5f/width,.5f/height,1-.5f/width,1-.5f/height}, sizeof k.bounds);
    memcpy(k.tune, (float[]){1,8192.f/314.159265359f,.73f,!legacy}, sizeof k.tune);
    k.lamps[0] = (LampPoolLight){.position={0,0,12,484},.rgb={1,1,1,.85f},.range={170,18,121,0}};
    const uint32_t rect[] = {0,0,width,height};
    id<MTLRenderPipelineState> pso = lamp_pool_pipeline(scene.pixelFormat, 1);
    assert(pso);
    lamp_pool_draw(pso, scene, z, receiver_mask(z,1,legacy), rect, &k);
    [cmd commit]; [cmd waitUntilCompleted];
    assert(cmd.status==MTLCommandBufferStatusCompleted);
    uint8_t sample[4];
    [scene getBytes:sample bytesPerRow:4 fromRegion:MTLRegionMake2D(width/2,height/2,1,1) mipmapLevel:0];
    if(wedge){
        uint8_t nearby[4];
        [scene getBytes:nearby bytesPerRow:4 fromRegion:MTLRegionMake2D(width/2+4,height/2,1,1) mipmapLevel:0];
        printf("MW BGRA8 mask edge %u/%u\n",sample[1],nearby[1]);
        return nearby[1]<50 || abs(sample[1]-nearby[1])>.05f*nearby[1];
    }
    if(bright){
        printf("MW BGRA8 overlap %u/255 (background 153/255)\n",sample[1]);
        return sample[1]>=250;
    }
    printf("MW BGRA8 lamp %u/255 (unlit 6/255)\n", sample[1]);
    return sample[1] < 50;
}}
'''
    old = shared.replace(',float4 scene [[color(0)]]','').replace('return scene;"', 'return float4(0);"')
    # The old blend control has no destination colour for the traffic contribution.
    old = old.replace('scene=traffic_colour(scene,p,c,traffic_contact(ground,i.uv,c),walls);', '(void)0;')
    old = old.replace('if(c.tunnel.w>0)fill=tunnel_light(scene.rgb,p,n,c,tint);', '')
    fetch = r'"return lamp_pool_colour(scene,lux,cover,c,tint)+float4(fill*cover,0);}\n"'
    multiply = ('"float knee=c.k.tune.z;float light=knee*(1-exp(-lux/knee))*c.k.tune.y;"\n'
                r'"return float4(c.lamps[0].rgb.xyz*(light*cover),0);}\n"')
    assert old.count(fetch) == 1
    old = old.replace(fetch, multiply)
    old = old.replace('#if !defined(NFS_GAME) || NFS_GAME == NFS_GAME_PRIVATE\n        d.colorAttachments',
                      '#if 1\n        d.colorAttachments')
    measured = []
    for name, source, expected in (('mw-pool', shared, 0), ('mw-blend-control', old, 1)):
        code, exe = path / (name + '.m'), path / name
        code.write_text(prefix + source + body)
        build = subprocess.run(['clang', '-I', str(ROOT / 'runtime'), '-I', str(ROOT / 'recomp'), '-O1', '-w', '-fobjc-arc',
                                str(code), '-framework', 'Foundation', '-framework', 'Metal', '-o', str(exe)],
                               capture_output=True, text=True)
        assert build.returncode == 0, build.stderr[-4000:]
        run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=45)
        assert run.returncode == expected, run.stdout + run.stderr
        measured.append(f'{name}: {run.stdout.strip()}')
        if name == 'mw-pool':
            for args, status in ((['bright', 'legacy'], 1), (['bright'], 0),
                                 (['wedge', 'legacy'], 1), (['wedge'], 0)):
                run = subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=45)
                assert run.returncode == status, run.stdout + run.stderr
                measured.append(f"{name} {' '.join(args)}: {run.stdout.strip()}")
    return '\n'.join(measured) + '\n'


def main():
    if not (ROOT / 'recomp/out/carbon-base/image.json').is_file():
        print('SKIP private lamplight: private image absent')
        return 3
    feature = json.loads((ROOT / 'recomp/private_runtime/features/lamplight.json').read_text())
    assert feature['staged_sources']['carbon_lamplight.h'] == 'carbon_lamplight.h'
    post = (ROOT / 'runtime/render_post.m').read_text()
    production = (PRIVATE / 'carbon_lamplight.h').read_text()
    assert hashlib.sha256(production.encode()).hexdigest() == feature['bindings']['carbon_lamplight.h']['sha256']
    shared = (ROOT / 'runtime/lamp_pools.h').read_text()
    shader_source = shared[shared.index('static const char *lamp_pool_shader ='):]
    carbon = shader_source.split('\n#else\n"#if GB_MODE', 1)[0] + ';\n'
    carbon = re.sub(r'#if defined\(NFS_GAME\) && NFS_GAME == NFS_GAME_MW\n.*?\n#endif\n', '', carbon, flags=re.S)
    reference = re.sub(r'\n#if LAMP_TILES\n.*?(?:\n#else\n(.*?))?\n#endif\n', lambda m: (m[1] or '').rstrip(), shader(carbon, 'lamp_pool_shader'), flags=re.S)
    reference = reference.replace('buffer(0)]]){\n', 'buffer(0)]]){')
    assert hashlib.sha256(reference.encode()).hexdigest() == '4ced1b77fe7037d77364e4e7335ac3148999929c0ba67d5ce3a46da06d867a32'
    assert hashlib.sha256(shader(shared, 'lamp_pool_vertex').encode()).hexdigest() == '88c51bc22f3ad91392ff238e40b26a6e7b66b226c487983725cc657c44c19462'
    original_multiply = 'float4(scene.rgb*(1+c.lamps[0].rgb.xyz*(light*cover)),scene.a)'
    # With the tunnel fade at zero, both paths still use the original white.
    assert shared.count('float3 tint=c.tunnel.w>0?c.tunnel.xyz:c.lamps[0].rgb.xyz') == 2
    assert original_multiply in shared.replace('tint*(light*cover)', 'c.lamps[0].rgb.xyz*(light*cover)')
    assert hashlib.sha256(original_multiply.encode()).hexdigest() == '574d57b4a12dd88159f1a5314a87ad0694d5bac32aaa2d4413dd5d258559f36b'
    production = production.replace('#include "lamp_pools.h"', shared)
    shaders = 'static const char *contact=' + json.dumps(shader(post, 'ssao_legacy_src')) + ';\n'
    source = HARNESS.replace('SHADERS', shaders).replace('PRODUCTION', production)
    with tempfile.TemporaryDirectory(prefix='private-lamplight-') as directory:
        path = Path(directory)
        (path / 'fixture.m').write_text(source)
        build = subprocess.run(['clang', '-I', str(PRIVATE), '-I', str(ROOT / 'runtime'), '-O1', '-w', '-fobjc-arc', str(path / 'fixture.m'), '-framework', 'Foundation', '-framework', 'Metal', '-o', str(path / 'fixture')], capture_output=True, text=True)
        assert build.returncode == 0, build.stderr[-4000:]
        run = subprocess.run([str(path / 'fixture'), str(path)], capture_output=True, text=True, timeout=90)
        proof = ROOT / '.metal-cache/proof-tests/lamplight.txt'
        proof.parent.mkdir(parents=True, exist_ok=True)
        proof.write_text(run.stdout + run.stderr)
        print(run.stdout, run.stderr[-3000:], end='')
        if run.returncode == 3:
            return 3
        assert run.returncode == 0, run.stderr[-3000:]
        missing = subprocess.run([str(path / 'fixture'), str(path), '--drop-tile-light'],
                                 capture_output=True, text=True, timeout=90)
        assert missing.returncode == 1 and '!missing && !changed' in missing.stderr, missing.stderr
        missing_line = re.search(r'^Carbon samples=1 tiles changed=[1-9]\d* missing=[1-9]\d*$', missing.stdout, re.M)
        assert missing_line, missing.stdout
        print('BROKEN tile light dropped (rejected):', missing_line[0])
        measured = mw_pool_fixture(path, shaders, shared)
        print(measured, end='')
        broken = production.replace('lighting_colour_adapt(lamp.rgb);', '/* missing adaptation */')
        assert broken != production
        (path / 'fixture.m').write_text(HARNESS.replace('SHADERS', shaders).replace('PRODUCTION', broken))
        control_build = subprocess.run(['clang', '-I', str(PRIVATE), '-I', str(ROOT / 'runtime'), '-O1', '-w', '-fobjc-arc', str(path / 'fixture.m'), '-framework', 'Foundation', '-framework', 'Metal', '-o', str(path / 'broken')], capture_output=True, text=True)
        assert control_build.returncode == 0, control_build.stderr[-4000:]
        control = subprocess.run([str(path / 'broken'), str(path)], capture_output=True, text=True, timeout=90)
        assert control.returncode == 1
        assert 'dxy<.003' in control.stderr, control.stderr
        print('BROKEN production without adaptation (rejected):', control.stdout.strip().splitlines()[-1])
        unadapted = production.replace('lighting_colour_white(LAMP_POOL_WARM_K,w);', 'planck_white_unadapted(LAMP_POOL_WARM_K,w);')
        assert unadapted != production
        (path / 'fixture.m').write_text(HARNESS.replace('SHADERS', shaders).replace('PRODUCTION', unadapted))
        warm_build = subprocess.run(['clang', '-I', str(PRIVATE), '-I', str(ROOT / 'runtime'), '-O1', '-w', '-fobjc-arc', str(path / 'fixture.m'), '-framework', 'Foundation', '-framework', 'Metal', '-o', str(path / 'warm')], capture_output=True, text=True)
        assert warm_build.returncode == 0, warm_build.stderr[-4000:]
        warm = subprocess.run([str(path / 'warm'), str(path)], capture_output=True, text=True, timeout=90)
        assert warm.returncode == 1 and 'warm_dxy<.003' in warm.stderr, (warm.stdout, warm.stderr)
        print('BROKEN warm lamp without D65 adaptation (rejected):', [l for l in warm.stdout.splitlines() if 'warm 2700' in l][-1])
        cut = ('"float raw=ao_depth(z,i.uv,c.k);if(raw>=0.999999||mask.sample(pt,c.k.rect.xy+i.uv*c.k.rect.zw).r<0.999)return float4(0);"\n'
               '"float3 p=ao_point(i.uv,raw,c.k),n=ao_normal(z,i.uv,c.k),energy=float3(0);"')
        assert hashlib.sha256(cut.encode()).hexdigest() == 'b41052984b48254b4928d6333ed5182c84e16ca7400b8336ec8218353fa9b3b2', hashlib.sha256(cut.encode()).hexdigest()
        weighted = production.split('"float raw=', 1)[1].split('energy=float3(0);"', 1)[0]
        cut_production = production.replace('"float raw=' + weighted + 'energy=float3(0);"', cut).replace('"return float4(energy*cover,0);}', '"return float4(energy,0);}')
        assert cut_production != production and cut_production.count('energy*cover') == 0
        (path / 'fixture.m').write_text(HARNESS.replace('SHADERS', shaders).replace('PRODUCTION', cut_production))
        cut_build = subprocess.run(['clang', '-I', str(PRIVATE), '-I', str(ROOT / 'runtime'), '-O1', '-w', '-fobjc-arc', str(path / 'fixture.m'), '-framework', 'Foundation', '-framework', 'Metal', '-o', str(path / 'cut')], capture_output=True, text=True)
        assert cut_build.returncode == 0, cut_build.stderr[-4000:]
        cut_run = subprocess.run([str(path / 'cut'), str(path)], capture_output=True, text=True, timeout=90)
        assert cut_run.returncode == 1 and 'faint>=' in cut_run.stderr, (cut_run.stdout, cut_run.stderr)
        print('BROKEN binary receiver cut (rejected):', [l for l in cut_run.stdout.splitlines() if 'faint' in l][-1])
        proof.write_text(run.stdout + run.stderr + '\n' + measured + '\nBROKEN\n' +
                         missing.stdout + missing.stderr + control.stdout + control.stderr)
        return 0


if __name__ == '__main__':
    sys.exit(main())
