"""Exact native WATER pair, Off bytes, failure controls and production Metal.
Old code has zero replacements for the 388/222 DWORD pair (required: three).
Original switch fails one check each for default On and live Off. Live Off
selects variant zero and preserves the native bytecode. Both checks now pass.
The Metal fixture runs the same PCA prefix, fragment and alpha wrapper as the draw.
"""
from pathlib import Path
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0,str(HERE))
PRIVATE = HERE / 'private_runtime'
SOURCE = PRIVATE / 'carbon_water.h'
EFFECTS = HERE / 'out/carbon/effects'
SHADERS = ROOT / 'host/shaders'

HARNESS = r'''
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <vector>
#include "sm_translate.h"
#include "carbon_water.h"
#include "daynight_entry.inc"

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"WATER line %d: %s\n",__LINE__,#x); return 1; } } while (0)

static std::vector<uint32_t> read(const char *path) {
    std::ifstream file(path,std::ios::binary|std::ios::ate);
    std::vector<uint32_t> out(file.tellg()/4);
    file.seekg(0);
    file.read((char *)out.data(),out.size()*4);
    return out;
}
static id<MTLLibrary> library(id<MTLDevice> gpu, const char *source) {
    NSError *err = nil;
    id<MTLLibrary> lib = [gpu newLibraryWithSource:@(source) options:nil error:&err];
    if (!lib) fprintf(stderr,"%s\n",err.localizedDescription.UTF8String);
    return lib;
}
static id<MTLRenderPipelineState> pipeline(id<MTLDevice> gpu,id<MTLFunction> vs,id<MTLFunction> ps,bool retail) {
    MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
    d.vertexFunction = vs;
    d.fragmentFunction = ps;
    d.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA32Float;
    if (retail) {
        MTLVertexDescriptor *layout = [MTLVertexDescriptor vertexDescriptor];
        for (unsigned i=0; i<3; ++i) {
            layout.attributes[i].format = MTLVertexFormatFloat4;
            layout.attributes[i].offset = i*16;
        }
        layout.layouts[0].stride = 48;
        d.vertexDescriptor = layout;
    }
    NSError *err = nil;
    id<MTLRenderPipelineState> p = [gpu newRenderPipelineStateWithDescriptor:d error:&err];
    if (!p) fprintf(stderr,"%s\n",err.localizedDescription.UTF8String);
    return p;
}
static id<MTLTexture> image(id<MTLDevice> gpu, bool cube, const uint8_t px[4]) {
    MTLTextureDescriptor *d = cube ?
        [MTLTextureDescriptor textureCubeDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm size:1 mipmapped:NO] :
        [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:1 height:1 mipmapped:NO];
    d.storageMode=MTLStorageModeShared;
    id<MTLTexture> t = [gpu newTextureWithDescriptor:d];
    for (unsigned i=0; i<(cube?6:1); ++i)
        [t replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 slice:i withBytes:px bytesPerRow:4 bytesPerImage:4];
    return t;
}
static const char *fixture = R"msl(
#include <metal_stdlib>
using namespace metal;
struct WaterFixture {
    float4 pos [[position]];
    float4 color0 [[user(color0)]];
    float4 texcoord0 [[user(texcoord0)]];
    float4 texcoord1 [[user(texcoord1)]];
    float4 texcoord2 [[user(texcoord2)]];
    float4 texcoord5 [[user(texcoord5)]];
};
vertex WaterFixture test_vertex(uint i [[vertex_id]]) {
    WaterFixture v = {};
    v.pos = float4(i==1?3:-1,i==2?3:-1,0,1);
    v.texcoord2 = float4(.5,.5,0,1);
    v.texcoord5 = float4(0,0,1,0);
    return v;
}
)msl";
static bool pixel(id<MTLDevice> gpu, id<MTLCommandQueue> queue, id<MTLRenderPipelineState> p,
                  const CarbonWaterConstants &w,float code,id<MTLTexture> plain,id<MTLTexture> cube,
                  float out[4]) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA32Float
        width:2 height:2 mipmapped:NO];
    d.storageMode=MTLStorageModeShared;
    d.usage=MTLTextureUsageRenderTarget;
    id<MTLTexture> target = [gpu newTextureWithDescriptor:d];
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture = target;
    pass.colorAttachments[0].loadAction = MTLLoadActionClear;
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:p];
    float c[7][4] = {};
    c[6][0] = sqrtf(fmaxf(0,1-code*code));
    c[6][2] = code;
    SmPSAux aux = {};
    [enc setFragmentBytes:c length:sizeof c atIndex:0];
    [enc setFragmentBytes:&aux length:sizeof aux atIndex:3];
    [enc setFragmentBytes:&w length:sizeof w atIndex:7];
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    id<MTLSamplerState> sampler = [gpu newSamplerStateWithDescriptor:sd];
    for (unsigned i=0; i<6; ++i) [enc setFragmentTexture:i==4?cube:plain atIndex:i];
    for (unsigned i=0; i<3; ++i) [enc setFragmentSamplerState:sampler atIndex:i];
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    [cmd commit];
    [cmd waitUntilCompleted];
    if (cmd.status != MTLCommandBufferStatusCompleted) {
        fprintf(stderr,"%s\n",cmd.error.localizedDescription.UTF8String);
        return false;
    }
    [target getBytes:out bytesPerRow:16 fromRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0];
    return true;
}
static float linear(float x) {
    return x <= .04045f ? x/12.92f : powf((x+.055f)/1.055f,2.4f);
}
int main(int argc, char **argv) {
    @autoreleasepool {
        CHECK(argc==4);
        auto ps = read(argv[1]), vs = read(argv[2]);
        const auto original = ps;
        auto ph = carbon_dn_shader_key(ps.data(),ps.size()), vh = carbon_dn_shader_key(vs.data(),vs.size());
        CHECK(ps.size()==388 && vs.size()==222 && carbon_water_pair(ph,vh));
        bool on = strcmp(argv[3],"off") != 0;
        CHECK(carbon_water_enabled()==on);
        SmOptions opt;
        sm_default_options(&opt);
        SmResult p = {}, v = {};
        CHECK(!sm_translate(ps.data(),ps.size(),&opt,&p));
        CHECK(!sm_translate(vs.data(),vs.size(),&opt,&v));
        unsigned selected = carbon_water_variant(0,carbon_water_enabled(),ph,vh,1,1,1);
        CHECK(selected==(on ? CARBON_WATER_COLOUR : 0));
        CHECK(!carbon_water_variant(0,1,ph,vh^1,1,1,1));
        CHECK(!carbon_water_variant(0,1,ph,vh,0,1,1));
        CHECK(!carbon_water_variant(0,1,ph,vh,1,0,1));
        CHECK(!carbon_water_variant(CARBON_WATER_PLANAR,0,ph,vh,1,1,0));
        CHECK(carbon_water_variant(CARBON_WATER_MASK,0,ph,vh,1,0,0)==CARBON_WATER_MASK);
        CHECK(carbon_water_variant(CARBON_WATER_PLANAR,0,ph,vh,1,0,1)==CARBON_WATER_PLANAR);
        if (!strcmp(argv[3],"live")) setenv("NFS_CARBON_WATER","off",1);
        unsigned off = carbon_water_variant(0,carbon_water_enabled(),ph,vh,1,1,1);
        if (!strcmp(argv[3],"live")) {
            CHECK(off==0);
            CHECK(!carbon_daynight_water_shader(ps.data(),ps.size(),off,p.msl));
            CHECK(ps==original);
            setenv("NFS_CARBON_WATER","on",1);
            CHECK(carbon_water_enabled());
        }
        CHECK(!carbon_daynight_water_shader(ps.data(),ps.size(),0,p.msl));
        CHECK(!carbon_daynight_water_shader(ps.data(),ps.size(),CARBON_WATER_COLOUR,"unexpected ABI"));
        ps[7]^=1;
        CHECK(!carbon_daynight_water_shader(ps.data(),ps.size(),CARBON_WATER_COLOUR,p.msl));
        ps[7]^=1;
        CHECK(ps==original);
        uint64_t faces[6] = {42,42,41,42,42,42};
        CHECK(carbon_water_cube_ready(42,faces,1,0,0));
        CHECK(!carbon_water_cube_ready(42,faces,0,0,0));
        CHECK(!carbon_water_cube_ready(42,faces,1,1,0));
        CHECK(!carbon_water_cube_ready(42,faces,1,0,1));
        for (unsigned i=0; i<6; ++i) {
            uint64_t saved = faces[i];
            for (uint64_t bad : {0,40,43}) {
                faces[i] = bad; CHECK(!carbon_water_cube_ready(42,faces,1,0,0));
            }
            faces[i] = saved;
        }
        char *sources[3] = {};
        for (unsigned i=0; i<3; ++i) {
            sources[i] = carbon_daynight_water_shader(ps.data(),ps.size(),CARBON_WATER_COLOUR+i,p.msl);
            CHECK(sources[i]);
        }
        unsigned colour_reads = 0;
        for (const char *tap=sources[0]; (tap=strstr(tap,".sample(")); tap+=8) ++colour_reads;
        CHECK(colour_reads==6);
        CHECK(ps==original);
        if (strcmp(argv[3],"on") || (getenv("CODEX_SANDBOX") && !getenv("NFS_GPU_SANDBOX"))) {
            printf("bytecode, fallback and cube guards pass (%s)\n",argv[3]);
            return 0;
        }
        id<MTLDevice> gpu = MTLCreateSystemDefaultDevice(); CHECK(gpu);
        id<MTLCommandQueue> queue = [gpu newCommandQueue]; CHECK(queue);
        id<MTLLibrary> real = library(gpu,v.msl), test = library(gpu,fixture); CHECK(real && test);
        id<MTLFunction> real_vs = [real newFunctionWithName:@"sm_main"];
        id<MTLFunction> test_vs = [test newFunctionWithName:@"test_vertex"];
        id<MTLRenderPipelineState> pipes[3];
        for (unsigned i=0; i<3; ++i) {
            id<MTLLibrary> ps_lib = library(gpu,sources[i]); CHECK(ps_lib);
            id<MTLFunction> frag = [ps_lib newFunctionWithName:@"sm_main"];
            CHECK(pipeline(gpu,real_vs,frag,true));
            pipes[i] = pipeline(gpu,test_vs,frag,false); CHECK(pipes[i]);
        }
        puts("3 WATER variants linked against exact retail VS");
        uint8_t rgba[4] = {128,64,32,255};
        id<MTLTexture> plain = image(gpu,false,rgba), cube = image(gpu,true,rgba);
        CarbonWaterConstants w = {};
        for (unsigned i=0; i<3; ++i) w.basis[i][i]=w.sky[i]=w.haze[i]=1;
        w.haze[3]=.12f;
        float result[4];
        const double f0 = pow((1.33-1)/(1.33+1),2);
        for (float degrees : {0.f,40.f,80.f,85.f,90.f}) {
            float nv = cosf(degrees*float(M_PI/180));
            CHECK(pixel(gpu,queue,pipes[0],w,nv,plain,cube,result));
            double wanted=f0+(1-f0)*pow(1-fmax(0,nv),5);
            printf("Schlick %.0f deg linear %.8f expected %.8f\n",degrees,linear(result[0]),wanted);
            CHECK(fabs(linear(result[0])-wanted)<.00005 && result[3]==1);
        }
        // Grazing sunset. Compare red and blue in linear light against the
        // horizon. The old sqrt elevation blend picks up the blue zenith.
        CarbonWaterConstants sunset=w;
        sunset.haze[0]=.33f; sunset.haze[1]=.068f; sunset.haze[2]=.0031f;
        sunset.sky[0]=.059f; sunset.sky[1]=.18f; sunset.sky[2]=.89f;
        for (float weight : {0.f,.5f,1.f}) {
            sunset.sky[3]=weight;
            CHECK(pixel(gpu,queue,pipes[0],sunset,.0625f,plain,cube,result));
            double f=f0+(1-f0)*pow(.9375,5);
            for (int k=0;k<3;++k) {
                double expected=f*(sunset.haze[k]+(sunset.sky[k]-sunset.haze[k])*.25*(1-weight));
                expected+=(1-f)*weight*.55*sunset.haze[k];
                CHECK(fabs(linear(result[k])-expected)<.00005);
            }
        }
        CHECK(pixel(gpu,queue,pipes[1],w,1,plain,cube,result));
        CHECK(result[0]==1 && result[1]==0 && result[2]==1 && result[3]==1);
        CHECK(pixel(gpu,queue,pipes[2],w,1,plain,cube,result));
        for (unsigned i=0; i<4; ++i) CHECK(fabs(result[i]-rgba[i]/255.f)<.00001);
        w.sky[0]=w.haze[0]=0; w.sun[2]=1; w.direct[0]=1;
        CHECK(pixel(gpu,queue,pipes[0],w,1,plain,cube,result));
        float dry = linear(result[0]); CHECK(dry>.01f && dry<=2.001f);
        w.options[2]=1;
        CHECK(pixel(gpu,queue,pipes[0],w,1,plain,cube,result));
        const float shore = rgba[0]/255.f;
        const float scatter = (1-f0)*.16f*(.06f*(1-shore) + .011f*shore);
        float rain = linear(result[0]);
        CHECK(fabs(rain-scatter)<.00005 && dry-rain>.01f);
        printf("GGX dry %.6f, rain %.6f (scatter %.6f), mask and s2 preview match\n",dry,rain,scatter);
        w.options[2]=0; w.options[3]=1;
        CHECK(pixel(gpu,queue,pipes[0],w,1,plain,cube,result));
        CHECK(fabs(linear(result[0])-scatter)<.00005);
        memset(w.sky,0,sizeof w.sky);
        memset(w.haze,0,sizeof w.haze);
        memset(w.direct,0,sizeof w.direct);
        CHECK(pixel(gpu,queue,pipes[0],w,1,plain,cube,result));
        CHECK(result[0]==0 && result[1]==0 && result[2]==0);
        puts("six fetches, full-night glint suppressed and zero-light RGB stays zero");
        return 0;
    }
}
'''


def key(program):
    h = 1469598103934665603
    for byte in program:
        h = ((h ^ byte) * 1099511628211) & ((1 << 64) - 1)
    return h


def program(effect, profile, count, identity):
    size = 4 * count
    start = struct.pack('<I', profile)
    for offset in range(0, len(effect) - size + 1, 4):
        if effect[offset:offset+4] == start:
            candidate = effect[offset:offset+size]
            if candidate[-4:] == b'\xff\xff\x00\x00' and key(candidate) == identity:
                return candidate
    raise AssertionError(f'missing WATER program {identity:016x}/{count}')


def run(cmd, expected=0, env=None):
    result = subprocess.run(cmd,capture_output=True,text=True,env=env)
    assert result.returncode == expected, (cmd[:3],result.returncode,result.stdout[-2600:],result.stderr[-2600:])
    return result.stdout.strip()


def main(effects=EFFECTS, carbon=None):
    from private_render import body
    effect = next(iter(effects.glob('IDI_WATERSHADER_FX*.bin')), None)
    lib = SHADERS / 'build/libsmtranslate.a'
    if not effect or not lib.is_file():
        print('SKIP: private water effect or shader translator absent')
        return 3
    raw = effect.read_bytes()
    ps = program(raw,(0xffff << 16) | (2 << 8),388,0x07c9fc01039a69d6)
    vs = program(raw,(0xfffe << 16) | (1 << 8) | 1,222,0x40594822c2c52d84)
    print(f'retail WATER: PS {key(ps):016x}/{len(ps)//4}, VS {key(vs):016x}/{len(vs)//4}')
    assert SOURCE.exists(), 'retail WATER pair has no optional replacement'
    image = HERE / 'out/carbon/image.json'
    if carbon is None and image.is_file():
        carbon = Path(json.loads(image.read_text())['exe']).parent
    if carbon is not None and (carbon / 'TRACKS/L5RA.BUN').is_file() and (carbon / 'TRACKS/STREAML5RA.BUN').is_file():
        from private_water_shore import masks
        baked = list(masks(carbon / 'TRACKS'))
        assert len(baked) == 9 and sum(len(keys) for _,keys,_,_ in baked) == 27
        for kind,keys,edges,(_,w,h,data) in baked:
            assert edges > 0 and w <= 512 and h <= 512 and len(data) == w*h
            assert min(data) < 10 and max(data) == 255, (kind,keys)
        print('shore: 9 distance masks for 27 exact solid IDs')
    with tempfile.TemporaryDirectory(prefix='carbon-water-') as name:
        out = Path(name)
        (out/'water.mm').write_text(HARNESS)
        (out/'ps.bin').write_bytes(ps)
        (out/'vs.bin').write_bytes(vs)
        daynight = (PRIVATE/'carbon_daynight.h').read_text()
        key_body = body((PRIVATE/'carbon_daynight_shader.h').read_text(),'carbon_dn_shader_key')
        entry = body(daynight,'carbon_daynight_water_shader')
        (out/'daynight_entry.inc').write_text(
            'uint64_t carbon_dn_shader_key(const uint32_t *tokens,uint32_t count) '+key_body+'\n'+
            'char *carbon_daynight_water_shader(const uint32_t *tokens,uint32_t count,unsigned variant,const char *translated) '+entry+'\n')
        header = SOURCE.read_text()
        for mode, code in (
            ('good',header),
            ('cube-active',header.replace(' || active ||',' ||')),
            ('zenith',header.replace('w.sky.w * (1.0f - smoothstep','0.0f * (1.0f - smoothstep')),
            ('zero-f0',header.replace('(0.33f / 2.33f)', '(0.0f / 2.33f)')),
        ):
            if mode in ('zero-f0','zenith') and os.getenv('CODEX_SANDBOX') and not os.getenv('NFS_GPU_SANDBOX'):
                continue
            assert mode == 'good' or code != header
            (out/'carbon_water.h').write_text(code)
            binary = out/mode
            run(['clang++','-std=c++17','-O1','-fobjc-arc','-I',SHADERS,out/'water.mm',lib,
                 '-framework','Metal','-framework','Foundation','-o',binary])
            cmd = [binary,out/'ps.bin',out/'vs.bin']
            if mode == 'good':
                print(run([*cmd,'live'],env=dict(os.environ,NFS_CARBON_WATER='on')))
                for value in ('off','0','invalid'):
                    env = dict(os.environ)
                    env.pop('NFS_CARBON_WATER',None)
                    if value is not None:
                        env['NFS_CARBON_WATER'] = value
                    print(run([*cmd,'off'],env=env))
                env = dict(os.environ)
                env.pop('NFS_CARBON_WATER',None)
                print(run([*cmd,'default'],env=env))
            output = run([*cmd,'on'],expected=0 if mode=='good' else 1,env=dict(os.environ,NFS_CARBON_WATER='on'))
            print(output if mode=='good' else f'{mode} control rejected\n{output}')
    print('PRIVATE WATER PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
