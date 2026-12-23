// Included by materials.m. Match wet driving groups in the main car pass to
// EmitterSystem::Render. Never edit the shared emitter data or particle pool.
typedef struct {
    uint32_t group;
    float pos[3], outward[2], speed, wet;
    int player;
} SprayWheel;
static SprayWheel spray_wheels[128], *spray_active;
static uint64_t spray_frame = UINT64_MAX;
static unsigned spray_count, spray_used;

// PlatStartParticleRender starts one emitter per draw. Resolve the collection
// here, before a slip plume detaches from its wheel. Dust shares the mist
// texture. The speed option only controls interpolation, not water optics.
static float spray_roof, spray_medium;
static void spray_light_constants(float k[4]) {
    k[2] = spray_roof;
    k[3] = spray_medium;
}
// The owner approved the brighter original light (12-23). Sky light stays Off until he has compared them.
static int spray_sky_light(void) {
    static int on = -1;
    if (on < 0) { const char *v = getenv("NFS_SPRAY_LIGHT"); on = v && !strcmp(v, "sky"); }
    if (diag_on && postfx_look_variant("sprayold")) return 0;
    if (diag_on && (postfx_look_variant("spraynew") || postfx_look_variant("spraysecond") ||
                    postfx_look_variant("spraycard"))) return 1;
    return on;
}
static void spray_light_start(Cpu *c) {
    spray_medium = -1; // keep the original light on non-tyre effects (e.g. race flares)
    spray_roof = 0;
    if (!spray_sky_light()) return;
    if ((particle_vid != 1 && particle_vid != 2) || M32(c->esp) != 0x503dfc) return;
    // EmitterGroup (0050C650), Attrib::Instance (00452380), GetCollectionKey (004528D0).
    uint32_t group = M32(c->edi+0x8c);
    uint32_t wrapper = group ? M32(group+0x70) : 0;
    uint32_t collection = wrapper ? M32(wrapper+4) : 0;
    // Collection+10 is the parent (00458C10). The wet group also has
    // children, and slide and skid can both inherit from the same parent.
    for (int i = 0; collection && i < 8; ++i, collection = M32(collection+0x10)) {
        uint32_t key = M32(collection+0x20);
        if (key == 0x98c0d7ac) { spray_medium = 1; break; } // fxtd_dr_asphalt_wet
        if (key == 0x0aee9ee6) { spray_medium = 0; break; } // terraindriving
    }
    if (spray_medium < 0) return;

    // Average shelter across the ends of this batch. Each sample covers
    // several metres so a narrow sign needn't shade the entire plume.
    for (int end = 0; end < 2; ++end) {
        uint32_t p = M32(c->edi+0x80+end*4);
        if (!p || p == c->edi+0x80) continue;
        float x = MF32(p+0x50), y = MF32(p+0x54), z = MF32(p+0x58);
        spray_roof += .1f * (rain_cover_wheel(x,y,z) +
            rain_cover_wheel(x-3,y,z) + rain_cover_wheel(x+3,y,z) +
            rain_cover_wheel(x,y-3,z) + rain_cover_wheel(x,y+3,z));
    }
}

static int spray_enabled(void) {
    // On with the port's own particles (owner 12-23). Retail and PC particles keep the original spray.
    static int forced = -2;
    if (forced == -2) {
        const char *value = getenv("NFS_TYRE_SPRAY");
        forced = value && *value ? !strcmp(value, "speed") : -1;
    }
    return forced >= 0 ? forced : particles_physical_enabled();
}

// A wheel under a branch or a sign keeps its spray: the wheel fades to dry over 0.4 s under a real roof.
// Taken per frame, 120 changes in 26 s of forest road blinked the whole trail (12-23).
static float spray_shelter(uint32_t tyre, int covered, float now) {
    static struct { uint32_t tyre; float time, dry; } wheels[256];
    unsigned k = (tyre * 2654435761u) >> 24, n = 0;
    while (wheels[k].tyre && wheels[k].tyre != tyre && now >= wheels[k].time && now - wheels[k].time <= .5f && ++n < 256) k = (k+1) & 255;
    float dt = now - wheels[k].time;
    if (wheels[k].tyre != tyre || !(dt >= 0 && dt <= .5f)) wheels[k].dry = covered;
    else wheels[k].dry = fminf(1, fmaxf(0, wheels[k].dry + (covered ? dt : -dt)/.4f));
    wheels[k].tyre = tyre;
    wheels[k].time = now;
    return wheels[k].dry;
}

static void spray_car(Cpu *c) {
    uint32_t call = M32(c->esp), matrix = M32(c->esp+16);
    if ((call != 0x7511ba && call != 0x75114d) || matrix < 0x130 ||
        M32(c->esp+4) != 0x919650 || M32(c->esp+36) || M32(0x925e90) != 6) return;
    uint32_t car = matrix - 0x130;
    if (M32(car+0x44) != c->ecx) return;
    uint32_t v = M32(car+0x38), rain = M32(0x9196b8);
    if (!v || !rain) return;
    if (spray_frame != dev.frames) {
        spray_frame = dev.frames;
        spray_count = spray_used = 0;
    }
    float speed = sqrtf(MF32(v)*MF32(v) + MF32(v+4)*MF32(v+4) + MF32(v+8)*MF32(v+8));
    if (!isfinite(speed)) return;
    int player = rt_paint_car(c);
    float wet = fminf(1, fmaxf(0, MF32(rain+0x36a0)));
    // The road stays wet after the rain. The game's own shelter flag follows the camera, so it only covers the player.
    int sheltered = M32(rain+0x234) && player;
    for (unsigned i = 0; i < 4 && spray_count < 128; ++i) {
        uint32_t t = M32(car+0x74+4*i);
        if (!t || M32(t+0xd0) != 0x98c0d7ac || !M32(t+0xd4)) continue;
        SprayWheel *w = &spray_wheels[spray_count++];
        w->group = M32(t+0xd4);
        w->player = player;
        memcpy(w->pos, G+t+0x70, 12);
        uint32_t other = M32(car+0x74+4*(i^1));
        for (int k = 0; k < 2; ++k)
            w->outward[k] = other ? (w->pos[k] - MF32(other+0x70+4*k)) * .55f : 0;
        w->speed = speed;
        w->wet = wet * (1 - spray_shelter(t, sheltered || rain_cover_wheel(w->pos[0], w->pos[1], w->pos[2]), MF32(0x009885D8u)));
    }
}

// Keep every native slot. Extra mist shares the source quad's UVs, colour,
// rotation, depth fade and lighting. Never reserve another simulation slot.
static unsigned spray_left, spray_extra, spray_written;
static float spray_gain, spray_life, spray_ratio;
static int spray_hide;
static uint32_t spray_previous;

static void spray_start(Cpu *c) {
    spray_active = NULL;
    // 00503df7: edi = Emitter, ebx = EmitterSystem. Emitter+8c is the parent.
    if (particle_vid != 1 || spray_frame != dev.frames || M32(c->esp) != 0x503dfc) return;
    for (unsigned i = 0; i < spray_count; ++i) {
        SprayWheel *w = &spray_wheels[i];
        if (w->group != M32(c->edi+0x8c)) continue;
        spray_hide = diag_on && postfx_look_variant("sprayhide");
        if (diag_on && postfx_look_variant("sprayoff")) return;
        spray_active = w;
        spray_previous = 0;
        spray_left = M32(c->esp+12);
        spray_extra = spray_written = 0;
        spray_ratio = fmaxf(0, w->speed / 17.8816f - 1);
        spray_gain = fminf(1, spray_ratio / 3);
        // The two mist emitters contribute about 42 of 52 births/s. Keep
        // pinpoint drops single and make up their distance deficit in mist.
        spray_ratio = fminf(8, 1.40f * spray_ratio);
        spray_life = .09f + .065f * spray_gain;
        unsigned used = M32(c->ebx) + spray_used;
        if (w->wet > 0 && !spray_hide && spray_ratio > 0 && used < 1024) {
            // PlatStart locks the requested vertex range. PlatEnd uses the
            // actual vertex count at 93cb08, trimmed as each quad is written.
            spray_extra = (unsigned)ceilf(spray_ratio) * spray_left;
            if (spray_extra > 1024-used) spray_extra = 1024-used;
            M32(c->esp+12) += spray_extra;
        }
        return;
    }
}

static void spray_quad(uint32_t p, uint32_t before) {
    SprayWheel *w = spray_active;
    uint32_t prev = spray_previous;
    spray_previous = p;
    --spray_left;
    float dx = MF32(p+0x50)-w->pos[0], dy = MF32(p+0x54)-w->pos[1];
    float distance = sqrtf(dx*dx + dy*dy);
    float fade = fminf(1, fmaxf(0, (spray_life*w->speed-distance)*.5f));
    unsigned count = 0;
    if (spray_extra && prev && fade > 0 && MF32(p+12) > .08f) {
        // Round fractional rates consistently over a source particle's life.
        float phase = ((p * 2654435761u) >> 16) / 65536.f;
        count = (unsigned)(spray_ratio + phase);
        if (count > spray_extra) count = spray_extra;
        uint32_t end = M32(PARTICLE_CURSOR+4);
        if (end < before+96*(1+count+spray_left)) count = 0;
    }
    uint32_t colour = M32(before+12);
    float alpha = (colour>>24) * (spray_hide ? 0 : w->wet);
    // Extend the visible tail of the authored fade without changing RGB.
    alpha *= 1 + .60f*spray_gain;
    float gain = fade * spray_gain;
    float size = 1 + .14f*gain;
    // Write the source last so every copy starts with the clamped native quad.
    for (int j = (int)count; j >= 0; --j) {
        float t = (float)j/(count+1);
        float move[3] = {0};
        if (j) for (int k = 0; k < 3; ++k)
            move[k] = t * (MF32(prev+0x50+4*k)-MF32(p+0x50+4*k));
        float lift = fminf(1, (distance + t*w->speed*.04f)/6);
        float spread = gain * lift * (.3f+t);
        // Keep the chase view clear even when the wake crosses the sightline
        // on bends. Move the whole plume outboard, including the native tail.
        if (w->player) spread += .75f * spray_gain * fminf(1, 2*lift);
        for (int k = 0; k < 2; ++k) move[k] += spread*w->outward[k];
        move[2] += gain * lift * (.28f + .55f*t);
        float a = alpha * (1 + .23f*gain) * (j ? fade : 1);
        uint32_t packed = (colour&0xffffff) | ((uint32_t)fminf(255,a+.5f)<<24);
        uint32_t dst = before+96*j;
        if (j) memcpy(G+dst, G+before, 96);
        for (int v = 0; v < 4; ++v) {
            uint32_t q = dst+24*v;
            for (int k = 0; k < 3; ++k) {
                float centre = MF32(p+0x50+4*k);
                MF32(q+4*k) += move[k] + (size-1)*(MF32(q+4*k)-centre);
            }
            M32(q+12) = packed;
        }
    }
    spray_used += count;
    spray_extra -= count;
    M32(PARTICLE_CURSOR) += 96*count;
    spray_written += 1+count;
    M32(0x93cb08) = 4*spray_written;
    if (!spray_left) spray_active = NULL;
}
