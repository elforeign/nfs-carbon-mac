"""






















"""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / 'recomp/private_runtime'
sys.path.insert(0, str(ROOT / 'runtime'))
import float_scene_copy_test as shared
sys.path.insert(0, str(PRIVATE))

# Independent native route inventory (three texture families, three levels).
TARGETS = [0xAB08F8, 0xAB0690, 0xAB0694] + [b + 4*i for b in (0xB42F48, 0xB42F54, 0xB42F60) for i in range(3)]
HOOKS = {0x71AAE0: 'allocate', 0x712D40: 'allocate', 0x73C340: 'allocate',
         0x72EBA0: 'world', 0x729770: 'dispatch', 0x713020: 'texture'}

NATIVE_FRAGMENTS = {'0071AAE0': '43bd25a471735cf0245941a228849e49856b2a150697581b90fe205229c9e35a', '00712D40': 'd8c6da5ec945f60cdaaf341e422fc76a55c9244c3bcda818028c99114bc9ffe3', '0073C340': 'bb5afed952a8502565f39b3bc3a0940dcd58602c8186837655a8833497ebcf48', '0072EBA0': 'd550100e592e7eca1eb0e989fb84731709ad9b5f22833785011305ad94b98abb', '00729770': '4b52c63742dbb341bdd1fb1c9cef4ce39a76cee1bb0e366dc44b39784c4f8491', '00713020': '2abdcd4156f901fd9a9c8181d88767ef2c9c6c73f421dc5fe04615098864e70b'}

EXTRA = r'''
#include <math.h>
#define HDRCLIP_IMPLEMENTATION
#undef hdrclip_scan
#include "hdrclip.h"
#define hdrclip_scan(...) ((void)0)
static uint64_t hc_frame;
static int hc_finished;
static id<MTLBuffer> hc_buffer,hc_pairs;
enum {HC_COUNTERS=HC_STAGES*2+256};
void render_float_scene_begin(void);
void hdrclip_finish(void){}
INIT
RESOLVE
static void carbon_hdr_dispatch_begin(void){}
static void carbon_hdr_copy_observe(void){carbon_hdr_copy_pending=0;}
SELECT
enum { BB_HOST_QUAD, BB_HOST_GAMMA, BB_HOST_HDR, BB_HOST_COPY };
static void blackbox_render_host(uint64_t serial,uint32_t id){}
static id<MTLBlitCommandEncoder> gpt_blit(id<MTLCommandBuffer> cb,const char *fmt,...){return [cb blitCommandEncoder];}
RenderTex *surface_rt(uint32_t s);
POST_COPY
'''
MAIN = r'''
static void init_blit(void){
 NSError *error=nil;blit_lib=[mtl newLibraryWithSource:[NSString stringWithUTF8String:blit_src] options:nil error:&error];
 MTLRenderPipelineDescriptor *p=[MTLRenderPipelineDescriptor new];p.vertexFunction=[blit_lib newFunctionWithName:@"blit_vs"];p.fragmentFunction=[blit_lib newFunctionWithName:@"blit_fs"];p.colorAttachments[0].pixelFormat=MTLPixelFormatBGRA8Unorm;
 blit_pso=[mtl newRenderPipelineStateWithDescriptor:p error:&error];CHECK(blit_pso,"blit pipeline");
 MTLSamplerDescriptor *s=[MTLSamplerDescriptor new];s.minFilter=s.magFilter=MTLSamplerMinMagFilterNearest;blit_point=[mtl newSamplerStateWithDescriptor:s];
 s.minFilter=s.magFilter=MTLSamplerMinMagFilterLinear;blit_linear=[mtl newSamplerStateWithDescriptor:s];
}
static unsigned calls;
static void original(Cpu *c){++calls;c->eax=123;c->esp+=4;}
static void clear_color(id<MTLTexture> t, MTLClearColor color){
 MTLRenderPassDescriptor *p=[MTLRenderPassDescriptor renderPassDescriptor];p.colorAttachments[0].texture=t;
 p.colorAttachments[0].loadAction=MTLLoadActionClear;p.colorAttachments[0].storeAction=MTLStoreActionStore;
 p.colorAttachments[0].clearColor=color;
 [[cmd renderCommandEncoderWithDescriptor:p] endEncoding];
}
static void clear_texture(id<MTLTexture> t){clear_color(t,MTLClearColorMake(4,2,1.5,1));}
static NSData *snapshot(id<MTLTexture> texture, NSUInteger width, NSUInteger height, NSUInteger pixel_bytes){
 NSUInteger row=width*pixel_bytes,pitch=(row+255)&~255ul;
 id<MTLBuffer> buffer=[mtl newBufferWithLength:pitch*height options:MTLResourceStorageModeShared];
 id<MTLBlitCommandEncoder> blit=[cmd blitCommandEncoder];
 [blit copyFromTexture:texture sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
     sourceSize:MTLSizeMake(width,height,1) toBuffer:buffer destinationOffset:0 destinationBytesPerRow:pitch destinationBytesPerImage:0];
 [blit endEncoding];[cmd commit];[cmd waitUntilCompleted];
 CHECK(cmd.status==MTLCommandBufferStatusCompleted,"snapshot GPU completion");
 cmd=[queue commandBuffer];
 NSMutableData *packed=[NSMutableData dataWithCapacity:row*height];
 for(NSUInteger y=0;y<height;++y)[packed appendBytes:(const char *)buffer.contents+y*pitch length:row];
 return packed;
}
static uint32_t snapshot_pixel(id<MTLTexture> texture){
 return *(const uint32_t *)snapshot(texture,1,1,4).bytes;
}
static id<MTLTexture> composition_input;
enum { COMPOSE_WIDTH=48, COMPOSE_HEIGHT=16 };
static void native_final(Cpu *c){
 original(c);
 blit_quad(composition_input,MTLRegionMake2D(0,0,3,1),bb_rt.ms?:bb_rt.tex,0,0,
     MTLRegionMake2D(0,0,COMPOSE_WIDTH,COMPOSE_HEIGHT),0);
 bb_rt.stale=bb_rt.ms!=nil;
}
static void draw_hud(void){
 NSString *shader=@"#include <metal_stdlib>\nusing namespace metal;\n"
 "vertex float4 hud_vs(uint v [[vertex_id]]) {float2 p=float2((v<<1)&2,v&2);return float4(p*float2(2,-2)+float2(-1,1),0,1);}"
 "fragment float4 hud_fs(float4 p [[position]]) {return float4(2,2,2,p.x<32 ? 1 : .5);}";
 id<MTLTexture> target=bb_rt.ms?:bb_rt.tex;
 NSError *error=nil;
 id<MTLLibrary> lib=[mtl newLibraryWithSource:hdrclip_world_source(shader,1,0,0) options:nil error:&error];
 MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
 pd.vertexFunction=[lib newFunctionWithName:@"hud_vs"];pd.fragmentFunction=[lib newFunctionWithName:@"hud_fs"];
 pd.rasterSampleCount=target.sampleCount;
 MTLRenderPipelineColorAttachmentDescriptor *ca=pd.colorAttachments[0];
 ca.pixelFormat=target.pixelFormat;
 ca.blendingEnabled=YES;
 ca.sourceRGBBlendFactor=MTLBlendFactorSourceAlpha;
 ca.destinationRGBBlendFactor=MTLBlendFactorOneMinusSourceAlpha;
 id<MTLRenderPipelineState> pso=[mtl newRenderPipelineStateWithDescriptor:pd error:&error];
 if(!pso){fprintf(stderr,"FAIL HUD pipeline: %s\n",error.localizedDescription.UTF8String);exit(1);}
 MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];
 pass.colorAttachments[0].texture=target;
 pass.colorAttachments[0].loadAction=MTLLoadActionLoad;
 pass.colorAttachments[0].storeAction=MTLStoreActionStore;
 id<MTLRenderCommandEncoder> e=[cmd renderCommandEncoderWithDescriptor:pass];
 [e setRenderPipelineState:pso];
 [e setScissorRect:(MTLScissorRect){16,8,32,8}];
 if(hdrclip_float_store_active()){
  unsigned policy=float_scene_store_policy(target.pixelFormat,dev.backbuffer);
  [e setFragmentBytes:&policy length:sizeof policy atIndex:27];
 }
 [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[e endEncoding];
 bb_rt.stale=bb_rt.ms!=nil;
}
static NSData *composition_drawable(MTLPixelFormat format){@autoreleasepool{
 layer=[CAMetalLayer layer];
 layer.device=mtl;
 layer.framebufferOnly=NO;
 layer.wantsExtendedDynamicRangeContent=format==MTLPixelFormatRGBA16Float;
 layer.pixelFormat=format;
 layer.drawableSize=CGSizeMake(COMPOSE_WIDTH,COMPOSE_HEIGHT);
 id<CAMetalDrawable> drawable=[layer nextDrawable];
 CHECK(drawable && drawable.texture.pixelFormat==format,"composition drawable format");
 if(!drawable)return nil;
 CHECK(present_copy()==1,"composition present copy");
 MTLRegion region=MTLRegionMake2D(0,0,COMPOSE_WIDTH,COMPOSE_HEIGHT);
 quad_into(cmd,hdr_output_on?hdr_present_tex:present_tex,region,drawable.texture,0,0,region,1);
 NSData *pixels=snapshot(drawable.texture,COMPOSE_WIDTH,COMPOSE_HEIGHT,format==MTLPixelFormatRGBA16Float?8:4);
 presenting=0;
 layer=nil;
 return pixels;
}}
static double decode(double code){return code<=.04045?code/12.92:pow((code+.055)/1.055,2.4);}
static double encode(double linear){return linear<=.0031308?linear*12.92:1.055*pow(linear,1.0/2.4)-.055;}
static void test_carbon_composition(void){
 MTLTextureDescriptor *d=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:3 height:1 mipmapped:NO];
 d.storageMode=MTLStorageModeShared;
 composition_input=[mtl newTextureWithDescriptor:d];
 const _Float16 input[]={0.5,0.5,0.5,1, 1,1,1,1, 2,2,2,1};
 [composition_input replaceRegion:MTLRegionMake2D(0,0,3,1) mipmapLevel:0 withBytes:input bytesPerRow:sizeof input];
 M32(0x00A99BBCu)=6;
 M32(0x00AB04D8u)=dev.backbuffer;
 M32(0x00AB04F4u)=4;
 unsigned sdr_differences=0,sdr_bytes=0;
 for(unsigned samples=1;samples<=2;++samples){
  for(int floating=0;floating<=1;++floating){
   fs_world_rt=(RenderTex){0};fs_composite_rt=(RenderTex){0};
   cmd=[queue commandBuffer];++frame_serial;
   backbuffer_tex=texture(COMPOSE_WIDTH,COMPOSE_HEIGHT,MTLPixelFormatBGRA8Unorm,1);
   present_tex=texture(COMPOSE_WIDTH,COMPOSE_HEIGHT,MTLPixelFormatBGRA8Unorm,1);
   bb_rt=(RenderTex){.tex=backbuffer_tex};
   if(samples>1)bb_rt.ms=new_ms_texture(MTLPixelFormatBGRA8Unorm,48,16,samples);
   id<MTLTexture> legacy=bb_rt.tex;
   float_scene_on=floating;
   fixture_headroom=1;
   Cpu c={0};
   native_final(&c);draw_hud();msaa_resolve(&bb_rt);
   NSData *before=snapshot(bb_rt.tex,COMPOSE_WIDTH,COMPOSE_HEIGHT,4);
   carbon_hdr_dispatch(&c,native_final);
   render_carbon_hdr_hud(0x00730CDEu);draw_hud();msaa_resolve(&bb_rt);
   NSData *after=composition_drawable(MTLPixelFormatBGRA8Unorm);
   CHECK(after.length==before.length,"Off drawable byte count");
   if(after.length!=before.length)return;
   const uint8_t *a=before.bytes,*b=after.bytes;
   for(NSUInteger i=0;i<before.length;++i)sdr_differences+=a[i]!=b[i];
   sdr_bytes+=(unsigned)before.length;
   CHECK(bb_rt.tex==legacy && render_hdr_composition_headroom()==1,"native SDR target retained");
   fixture_headroom=4;
   hdr_output_on=1;
   carbon_hdr_dispatch(&c,native_final);
   render_carbon_hdr_hud(0x00730CDDu);
   CHECK(render_hdr_composition_headroom()==1,"a different target bind keeps the world phase");
   render_carbon_hdr_hud(0x00730CDEu);
   CHECK(render_hdr_composition_headroom()==4 && float_scene_store_policy(bb_rt.tex.pixelFormat,dev.backbuffer)==2,"HUD source range");
   draw_hud();msaa_resolve(&bb_rt);
   NSData *capture=composition_drawable(MTLPixelFormatRGBA16Float);
   CHECK(capture.length==COMPOSE_WIDTH*COMPOSE_HEIGHT*8,"EDR drawable byte count");
   if(capture.length!=COMPOSE_WIDTH*COMPOSE_HEIGHT*8)return;
   const _Float16 *pixels=capture.bytes;
   const _Float16 *hud=pixels+12*COMPOSE_WIDTH*4;
   double mid=pixels[8*4],white=pixels[24*4],peak=pixels[40*4],opaque=hud[24*4],blend=hud[40*4];
   double toned=1+3*(1-exp(-(decode(2)-1)/3));
   printf("Carbon drawable H=4 samples=%u floating=%d mid=%.8f white=%.8f peak=%.8f HUD=%.8f blend=%.8f\n",
       samples,floating,mid,white,peak,opaque,blend);
   CHECK(fabs(mid-decode(.5))<.001 && fabs(white-1)<.002,"world midpoint and white");
   // Use the MW ramp tolerance for the FP16 composition and drawable round trips.
   CHECK(fabs(peak-toned)<.009,"one Carbon shoulder");
   CHECK(peak>1 && peak<4,"world highlight inside headroom");
   CHECK(fabs(opaque-1)<.002,"HUD paper white");
   CHECK(fabs(blend-decode((1+encode(toned))/2))<.009,"shoulder before HUD blend");
   render_float_scene_present_end();
   CHECK(bb_rt.tex==legacy && render_hdr_composition_headroom()==1,"native target restored after Present");
   hdr_output_on=0;
  }
 }
 printf("Carbon Off drawable compared=%u differing=%u\n",sdr_bytes,sdr_differences);
 CHECK(sdr_bytes==12288 && sdr_differences==0,"Carbon Off drawable byte identity");
 fixture_headroom=1;float_scene_on=0;
}
static void test_post_snapshots(void){
 unsetenv("NFS_POST_CUTS");
 for(unsigned samples=1;samples<=2;++samples){
  cmd=[queue commandBuffer];M32(0x00AB04F4u)=3;
  for(unsigned h=3;h<=5;++h){
   id<MTLTexture> tex=texture(64,32,MTLPixelFormatBGRA8Unorm,1);
   copies[h]=(RenderTex){.tex=tex,.rt=1,.bytes=tex.allocatedSize};
   objects[h]=(Obj){.kind=h==3?K_SURFACE:K_TEXTURE,.fmt=21,.levels=1,.gpu=&copies[h]};
   if(h>3){
    objects[h+2]=(Obj){.kind=K_SURFACE,.fmt=21,.parent=h};
    clear_color(tex,MTLClearColorMake(0,0,0,1));
   }
  }
  RenderTex *scene=&copies[3];
  if(samples>1){scene->ms=new_ms_texture(MTLPixelFormatBGRA8Unorm,64,32,samples);scene->stale=1;}
  clear_texture(scene->ms?:scene->tex);
  id<MTLTexture> original=scene->tex;
  CHECK(!render_carbon_post_copy(0,3,6),"unclassified copy keeps native path");
  CHECK(render_carbon_post_copy(0x0072E74E,3,6),"motion blur snapshot");
  CHECK((copies[4].tex==original)==(samples>1),"resolved storage handed off only with MSAA");
  CHECK(snapshot_pixel(copies[4].tex)==0xffffffffu,"motion blur snapshot pixel");
  CHECK(render_carbon_post_copy(0x00729827,3,6),"first post snapshot");
  CHECK(render_carbon_post_copy(0x00729852,3,7),"second post snapshot");
  msaa_resolve(scene);
  CHECK(snapshot_pixel(scene->tex)==0xffffffffu,"world resolves again after the texture swap");
  CHECK(snapshot_pixel(copies[4].tex)==0xffffffffu,"first snapshot survives second copy");
  CHECK(snapshot_pixel(copies[5].tex)==0xffffffffu,"second post snapshot pixel");
 }
}
/* Two representable MSAA values average above white but below half an ULP. */
static void boundary_texture(id<MTLTexture> t){
 NSError *error=nil;
 NSString *src=@"#include <metal_stdlib>\nusing namespace metal;\nvertex float4 vs(uint v [[vertex_id]]){float2 p=float2((v<<1)&2,v&2);return float4(p*2-1,0,1);}\nfragment float4 fs(float4 p [[position]],uint sid [[sample_id]]){if(p.x<1 && p.y<1)return float4(float3(sid<2?0.99951171875f:1.0009765625f),1);return float4(4,2,1.5,1);}";
 id<MTLLibrary> l=[mtl newLibraryWithSource:src options:nil error:&error];
 MTLRenderPipelineDescriptor *d=[MTLRenderPipelineDescriptor new];d.vertexFunction=[l newFunctionWithName:@"vs"];d.fragmentFunction=[l newFunctionWithName:@"fs"];d.colorAttachments[0].pixelFormat=t.pixelFormat;d.rasterSampleCount=t.sampleCount;
 id<MTLRenderPipelineState> p=[mtl newRenderPipelineStateWithDescriptor:d error:&error];CHECK(p,"boundary pipeline");
 MTLRenderPassDescriptor *rp=[MTLRenderPassDescriptor renderPassDescriptor];rp.colorAttachments[0].texture=t;rp.colorAttachments[0].loadAction=MTLLoadActionDontCare;rp.colorAttachments[0].storeAction=MTLStoreActionStore;
 id<MTLRenderCommandEncoder> e=[cmd renderCommandEncoderWithDescriptor:rp];[e setRenderPipelineState:p];[e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];[e endEncoding];
}
static unsigned long long lost,nonfinite,pixels;
static void inspect(id<MTLTexture> t){
 NSUInteger row=(t.width*8+255)&~255ul;
 id<MTLBuffer> b=[mtl newBufferWithLength:row*t.height options:MTLResourceStorageModeShared];
 id<MTLTexture> view=texture(t.width,t.height,MTLPixelFormatRGBA16Float,1);
 blit_quad(t,MTLRegionMake2D(0,0,t.width,t.height),view,0,0,MTLRegionMake2D(0,0,t.width,t.height),0);
 id<MTLBlitCommandEncoder> e=[cmd blitCommandEncoder];
 [e copyFromTexture:view sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(t.width,t.height,1) toBuffer:b destinationOffset:0 destinationBytesPerRow:row destinationBytesPerImage:row*t.height];[e endEncoding];
 [cmd commit];[cmd waitUntilCompleted];CHECK(cmd.status==MTLCommandBufferStatusCompleted,"GPU completion");
 for(NSUInteger y=0;y<t.height;y++)for(NSUInteger x=0;x<t.width;x++){
  const _Float16 *v=(const _Float16 *)((const char *)b.contents+y*row+x*8);
  int nf=0;for(unsigned k=0;k<4;k++)nf|=!isfinite((float)v[k]);nonfinite+=nf;
  for(unsigned k=0;k<3;k++)lost+=(float)v[k]<=1; ++pixels;
 }
 cmd=[queue commandBuffer];
}
static void setup_targets(unsigned samples){
 memset(objects,0,sizeof objects);memset(copies,0,sizeof copies);
 dev.pp[0]=257;dev.pp[1]=129;
 for(unsigned i=0;i<12;i++){
  uint32_t h=4+2*i; M32(carbon_hdr_address(i))=h;
  unsigned level=i<3?0:(i-3)%3+1,w=257>>level,ht=129>>level;
  objects[h]=(Obj){.kind=i?K_TEXTURE:K_SURFACE,.fmt=21,.w=w,.h=ht,.usage=1,.gpu=&copies[h]};
  objects[h+1]=(Obj){.kind=K_SURFACE,.parent=h,.fmt=21,.w=w,.h=ht};
  copies[h]=(RenderTex){.tex=texture(w,ht,MTLPixelFormatBGRA8Unorm,1),.rt=1};
  if(!i && samples>1)copies[h].ms=new_ms_texture(MTLPixelFormatBGRA8Unorm,w,ht,samples);
  copies[h].bytes=copies[h].tex.allocatedSize;
 }
 objects[30]=(Obj){.kind=K_TEXTURE,.fmt=21,.usage=1,.gpu=&copies[30]};
 copies[30]=(RenderTex){.tex=texture(32,16,MTLPixelFormatBGRA8Unorm,1),.rt=1};copies[30].bytes=copies[30].tex.allocatedSize;
}
int main(int argc,char **argv){@autoreleasepool{
 mtl=MTLCreateSystemDefaultDevice();if(!mtl){puts("SKIP Metal unavailable");return 3;}
 queue=[mtl newCommandQueue];init_blit();
 if(argc==2 && !strcmp(argv[1],"composition")){
  test_carbon_composition();return failures!=0;
 }
 test_post_snapshots();
 test_carbon_composition();
 CHECK(carbon_hdr_rt(dev.backbuffer)==&bb_rt,"backbuffer ownership");
 CHECK(carbon_hdr_rt(dev.autodepth)==&ad_rt,"depth ownership");
 for(unsigned samples=1;samples<=4;samples+=3){
  cmd=[queue commandBuffer];setup_targets(samples);carbon_hdr_promotions=0;
  unsetenv("NFS_FLOAT_SCENE");setenv("NFS_HDR_OUTPUT","edr",1);hdrclip_init();
  CHECK(!float_scene_on,"HDR request does not opt in");render_float_scene_begin();
  CHECK(!carbon_hdr_promotions && copies[4].tex.pixelFormat==MTLPixelFormatBGRA8Unorm,"unset remains native");
  setenv("NFS_FLOAT_SCENE","off",1);hdrclip_init();CHECK(!float_scene_on,"explicit off");
  setenv("NFS_FLOAT_SCENE","on",1);hdrclip_init();CHECK(float_scene_on,"explicit on");
  render_float_scene_begin();CHECK(carbon_hdr_promotions==12,"all twelve owners promoted");
  render_float_scene_begin();CHECK(carbon_hdr_promotions==12,"no repeat allocation");
  float_scene_copy(30,MTLPixelFormatRGBA16Float);CHECK(copies[30].tex.pixelFormat==MTLPixelFormatBGRA8Unorm,"unclassified small texture");
  for(unsigned i=0;i<12;i++){CHECK(carbon_hdr_class(4+2*i)==(int)i,"owner classification");CHECK(carbon_hdr_class(5+2*i)==(int)i,"surface parent classification");CHECK(copies[4+2*i].tex.pixelFormat==MTLPixelFormatRGBA16Float,"float owner");}
  Cpu c={0};calls=0;carbon_hdr_allocate(&c,original);carbon_hdr_world(&c,original);carbon_hdr_dispatch(&c,original);carbon_hdr_texture(&c,original);
  CHECK(calls==4 && c.eax==123 && c.esp==16,"native bodies and ABI preserved");
  hdrclip_on=1;M32(0x00A99BBCu)=5;MF32(0x00B4CFD8u)=20;hc_frame=0;hc_finished=0;frame_serial=7;
  CHECK(hc_select(HC_WORLD)==HC_STAGES,"loading not selected");M32(0x00A99BBCu)=6;MF32(0x00B4CFD8u)=14.9;
  CHECK(hc_select(HC_WORLD)==HC_STAGES,"before sim threshold");MF32(0x00B4CFD8u)=15;
  carbon_hdr_world_phase=1;CHECK(hc_select(HC_OTHER)==HC_WORLD,"world attribution");carbon_hdr_world_phase=0;
  CHECK(hc_select(HC_OTHER)==HC_OTHER,"native post attribution");hc_finished=1;CHECK(hc_select(HC_COPY)==HC_STAGES,"one frame only");hdrclip_on=0;
  CHECK((copies[4].ms?copies[4].ms.sampleCount:1)==samples,"MSAA count preserved");
  CHECK(!copies[4].ms || (copies[4].ms.usage&MTLTextureUsageShaderRead),"MSAA readable without diagnostics");
  RenderTex *world=&copies[4];if(samples>1)boundary_texture(world->ms);else clear_texture(world->tex);world->stale=world->ms!=nil;
  M32(0x00AB04F4u)=4;carbon_hdr_world_resolve();msaa_resolve(world);inspect(world->tex);
  for(unsigned i=1;i<12;i++){
   RenderTex *r=&copies[4+2*i];
   if(argc>1 && i==1)r->tex=texture(r->tex.width,r->tex.height,MTLPixelFormatBGRA8Unorm,1);
   render_stretch(4,0,5+2*i,0,1);
   NSUInteger level,slice;id<MTLTexture> sampled=surface_target(5+2*i,&level,&slice);
   CHECK(sampled==r->tex && level==0 && slice==0,"sampling sees promoted parent");inspect(sampled);
  }
  [cmd commit];[cmd waitUntilCompleted];CHECK(cmd.status==MTLCommandBufferStatusCompleted,"last completion");
  cmd=[queue commandBuffer];setup_targets(samples);unsigned previous=carbon_hdr_promotions;render_float_scene_begin();CHECK(carbon_hdr_promotions==previous+12,"reset targets repromoted");[cmd commit];[cmd waitUntilCompleted];
 }
 printf("Carbon storage pixels=%llu clipped_channels=%llu nonfinite=%llu failures=%d\n",pixels,lost,nonfinite,failures);
 return failures || lost || nonfinite ? 1:0;
}}
'''


def carbon_source(path):
    result = subprocess.run(['unifdef', '-DNFS_GAME=2', '-DNFS_GAME_MW=1',
                             '-DNFS_GAME_PRIVATE=2'], input=path.read_text(),
                            capture_output=True, text=True)
    assert result.returncode in (0, 1), result.stderr
    return result.stdout


def make_harness():
    source = shared.mw_source(ROOT / 'runtime/render.m')
    # Reuse the shared native transport harness, selecting only this job's seams.
    source = source.replace('    if(g->tex.width!=dev.pp[0] || g->tex.height!=dev.pp[1])return;\n    NSUInteger w=dev.pp[0],h=dev.pp[1];', (PRIVATE / 'game_hdr_promote_size.h').read_text())
    start = source.index('void render_float_scene_begin(void) {')
    end = source.index('void render_float_scene_final(int preserve)', start)
    source = source[:start] + 'void render_float_scene_begin(void) {\n' + (PRIVATE / 'game_hdr_begin.h').read_text() + '}\n' + source[end:]
    start = source.index('void render_float_scene_final(int preserve) {')
    source = source[:start] + (PRIVATE / 'game_hdr_compose.h').read_text() + source[start:]
    start=source.index('void render_float_scene_post_target(uint32_t surface) {')
    end=source.index('// END float scene routing',start)
    source=source[:start]+'void render_float_scene_post_target(uint32_t surface) {\n'+(PRIVATE/'game_hdr_target.h').read_text()+'}\n'+source[end:]
    harness = shared.make_harness(source)
    harness = harness[:harness.index('static void init_blit(void){')] + MAIN
    harness = harness.replace('static uint32_t guest[64];','static uint32_t guest[0xC00000/4];').replace('#define MF32(a) 0.0f','#define MF32(a) (*(float *)&guest[(a)/4])')
    harness = harness.replace('if(samples>1){d.textureType', 'if(samples>1){d.usage=MTLTextureUsageRenderTarget;d.textureType')
    harness = harness.replace('objects[8]','objects[32]').replace('copies[8]','copies[32]').replace('h<8','h<32')
    copy_start = harness.index('static void render_hdr_world_copy(')
    copy_end = harness.index('\n', copy_start)
    harness = (harness[:copy_start] + 'void render_hdr_world_copy(id<MTLTexture>, id<MTLTexture>);'
               + harness[copy_end:])
    presenter = carbon_source(ROOT/'runtime/render_present.m')
    guard = carbon_source(ROOT/'runtime/hdrclip.m')
    production = (shared.section(presenter, 'static dispatch_queue_t present_q;', 'const char *render_hdr_output_status(')
                  + shared.section(presenter, 'static const char *const hdr_output_src', 'void render_hdr_output_init(')
                  + shared.section(presenter, 'static int present_copy(', 'static __attribute__((always_inline)) inline void present_draw('))
    fixtures = r'''
CAMetalLayer *layer;
static void brightness_init(void){}
int user32_window_occluded(void){return 0;}
static void hdr_output_error(const char *what, NSError *error){
 fprintf(stderr,"FAIL HDR %s: %s\n",what,error.localizedDescription.UTF8String);
}
static id<MTLLibrary> pipeline_library_source(NSString *source,const char *name,NSError **error){
 return [mtl newLibraryWithSource:source options:nil error:error];
}
'''
    guard_code = (shared.section(guard, 'typedef struct { uint64_t key;', 'static const char *hc_names')
                  + shared.section(guard, 'static NSString *hc_msl(', 'int hdrclip_test(')
                  + shared.section(guard, 'static NSString *hc_code(', '#include "game_hdrclip_select.h"'))
    harness = harness.replace(MAIN, fixtures + production + guard_code + MAIN)
    # Diagnostics are disabled in this transport fixture but init/select run as production.
    resolve=(PRIVATE/'game_hdrclip_finish.h').read_text().split('static void carbon_hdr_world_resolve(void) {',1)[1].split('static id<MTLTexture> carbon_hdr_source;',1)[0]
    resolve='static void carbon_hdr_world_resolve(void) {'+resolve
    init = ('int carbon_post_replay_enhanced;\n'
            'void carbon_post_enhanced_dispatch(Cpu *c, void (*original)(Cpu *)){original(c);}\n')
    init += (PRIVATE/'game_hdrclip_init.h').read_text().replace('#include "carbon_ao.h"','static void carbon_ao_init(void){}\nstatic void carbon_ao_apply(void){}')
    init=init.replace('#include "carbon_lamplight.h"','static void carbon_lamplight_init(void){}\nstatic void carbon_lamplight_apply(void){}')
    init=init.replace('#include "rt_sun.h"','static int rt_sun_requested(void){return 0;}\nstatic int rt_sun_carbon_post(RenderTex *a,RenderTex *b,uint32_t c){return 0;}\nstatic int rt_sun_applied(void){return 0;}')
    init=init.replace('#include "rt_path.h"',
                      'int rt_path_requested(void){return 0;}\n'
                      'int rt_path_carbon_post(RenderTex *a,RenderTex *b,uint32_t c){abort();}')
    counters = shared.section(guard, 'enum { HC_FAMILIES=', 'typedef struct { uint64_t key;')
    extra=EXTRA.replace('enum {HC_COUNTERS=HC_STAGES*2+256};', counters)
    extra=extra.replace('INIT',init).replace('SELECT',(PRIVATE/'game_hdrclip_select.h').read_text()).replace('RESOLVE',resolve)
    extra=extra.replace('POST_COPY',(PRIVATE/'carbon_post_copy.h').read_text())
    harness=harness.replace('static Map blit_pipelines;',extra+'\nstatic Map blit_pipelines;')
    return harness


def replace_once(source, old, new):
    assert source.count(old)==1, old
    return source.replace(old,new)


def composition_mutants(source):
    # Reapply the output shoulder to the world, leaving the HUD draw intact.
    tone = next(line for line in source.splitlines(keepends=True)
                if 'if(peak>1.0) c.rgb *=' in line)
    encode_world = '"    c.rgb=hdr_encode(c.rgb);\\n"\n'
    peak = '"    peak=max(c.r,max(c.g,c.b));\\n"\n'
    double = replace_once(source, encode_world, peak+tone+encode_world)
    # Move the shoulder to linear transport, where it also sees blended HUD.
    # The opaque HUD white and the unblended highlight still pass this control.
    decode_world = '"    c.rgb=hdr_decode(c.rgb); float peak=max(c.r,max(c.g,c.b));\\n"\n'
    decode_composite = '"    c.rgb=hdr_decode(min(pow(c.rgb,tone.xyz),float3(65504)));\\n"\n'
    delayed = replace_once(source, decode_world+tone, '"    c.rgb=hdr_decode(c.rgb);\\n"\n')
    delayed = replace_once(delayed, decode_composite, decode_composite
                           + '"    { float peak=max(c.r,max(c.g,c.b));\\n"\n'
                           + tone + '"    }\\n"\n')
    unbounded = replace_once(source, 'policy==2u?1.0f:65504.0f', '65504.0f')
    return [('DOUBLE', double, 'one Carbon shoulder'),
            ('AFTER HUD', delayed, 'shoulder before HUD blend'),
            ('UNBOUNDED HUD', unbounded, 'HUD paper white')]


def main():
    if not (ROOT/'recomp/out/carbon-base/image.json').is_file():
        print('SKIP private assets absent');return 3
    # Compare the generated retained originals with pinned retail fragments.
    for address,digest in NATIVE_FRAGMENTS.items():
        found=False
        for path in sorted((ROOT/'recomp/out/carbon-base').glob('NFSC_*.c')):
            source=path.read_text()
            match=re.search(r'void carbon_orig_'+address+r'\(Cpu [^)]*\)\s*\{',source)
            if not match:continue
            fragment=source[match.start():source.index('\n}',match.end())+2]
            fragment=fragment.replace('void carbon_orig_','void native_',1)
            assert hashlib.sha256(fragment.encode()).hexdigest()==digest,address
            found=True;break
        assert found,'missing retained native original '+address
    hooks=json.loads((PRIVATE/'hooks/picture_07.json').read_text())['hooks']
    assert {int(h['address'],16):h['provider'] for h in hooks} == {a:'carbon_hdr_'+n for a,n in HOOKS.items()}
    actual=[int(a,16) for a in re.findall(r'case \d+: return M32\(0x([0-9A-F]+)u\)',(PRIVATE/'game_hdrclip_init.h').read_text())]
    assert actual==TARGETS
    bind=shared.section((ROOT/'runtime/d3d9.m').read_text(), 'static int v_SetRenderTarget(', 'static int v_GetRenderTarget(')
    assert 'if (i == 0 && arg(c, 2) == dev.backbuffer) render_carbon_hdr_hud(M32(c->esp));' in bind
    with tempfile.TemporaryDirectory(prefix='private-picture-07-') as directory:
        tmp=Path(directory);fixture=tmp/'fixture.m';exe=tmp/'fixture'
        build=['clang','-O1','-w','-fobjc-arc','-I',ROOT/'runtime','-I',ROOT/'recomp',
               fixture,ROOT/'runtime/post_cuts.c','-framework','Foundation','-framework','Metal',
               '-framework','QuartzCore','-o',exe]
        def build_and_run(label, source, *args):
            fixture.write_text(source)
            shared.checked_run(build)
            result=subprocess.run([str(exe),*args],capture_output=True,text=True,timeout=180)
            entry=f'{label} {result.stdout}{result.stderr}'
            print(entry,end='',flush=True)
            proof.append(entry)
            return result

        proof=[]
        harness=make_harness()
        good=build_and_run('GOOD',harness)
        assert good.returncode in (0,3),(good.returncode,good.stderr)
        for label, source, failure in composition_mutants(harness):
            bad=build_and_run(label,source,'composition')
            if good.returncode==3:
                assert bad.returncode==3,(bad.returncode,bad.stderr)
            else:
                assert bad.returncode==1 and f'FAIL {failure} line=' in bad.stderr,bad.stderr
                if label=='AFTER HUD':
                    assert 'FAIL one Carbon shoulder' not in bad.stderr,bad.stderr
                    assert 'FAIL HUD paper white' not in bad.stderr,bad.stderr
        if good.returncode==3:
            print('SKIP: Metal device unavailable for Carbon drawable readback')
            return 3
        # The last build contains a HUD mutant. Restore the production fixture
        # before exercising the original storage-only controls.
        bad=build_and_run('UNORM',harness,'unorm')
        assert bad.returncode==1 and 'clipped_channels=0 ' not in bad.stdout,(bad.returncode,bad.stdout,bad.stderr)
        boundary=harness.replace('v.rgb=select(v.rgb,max(v.rgb,float3(1.0009765625f)),v.rgb>1.0f);','')
        boundary_bad=build_and_run('BOUNDARY',boundary)
        assert boundary_bad.returncode==1 and 'clipped_channels=9 ' in boundary_bad.stdout
        # Regression control for native special surfaces: ordinary lazy allocation
        # is invalid for the renderer-owned backbuffer/depth handles.
        mutant=harness.replace('    if(handle==dev.backbuffer)return &bb_rt;','').replace('    if(handle==dev.autodepth)return &ad_rt;','')
        mutant=mutant.replace('        scene->stale = 1;', '')
        surface_bad=build_and_run('SURFACE',mutant)
        assert surface_bad.returncode==1 and 'backbuffer ownership' in surface_bad.stderr and 'depth ownership' in surface_bad.stderr
        assert 'world resolves again after the texture swap' in surface_bad.stderr

    report=Path(os.environ.get('NFS_METAL_CACHE',ROOT/'.metal-cache'))/'private_picture_07_test.log'
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(''.join(proof))
    print('PASS private_picture_07_test');return 0

if __name__=='__main__':raise SystemExit(main())
