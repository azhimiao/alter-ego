#include "pavilion.hpp"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>
#include <thread>

namespace atrium {
constexpr float lens = .984f, horizon = .521f;
constexpr V camera(0,-6.65f,1.46f);
const V sun=unit({.78f,.55f,.916f});

// 低频噪声只用于天光和材料的轻微色差，所有采样都可以复现。
float hash(int32_t x,int32_t y) {
    uint32_t n=uint32_t(x)*35651729u+uint32_t(y)*10774577u;
    n^=n>>13;
    n*=2246822519u;
    n^=n>>16;
    return float(n&0xffffff)/16777216.f;
}
float noise(float x,float y) {
    int i=int(std::floor(x)), j=int(std::floor(y));
    float u=smooth(0,1,x-i),v=smooth(0,1,y-j);
    return mix(mix(hash(i,j),hash(i+1,j),u),mix(hash(i,j+1),hash(i+1,j+1),u),v);
}
float cloud(float x,float y) {
    float sum=0,weight=.46f;
    for(int octave=0;octave<7;octave++) {
        sum+=weight*noise(x,y);
        float a=x*1.853f-y*1.071f;
        y=y*1.853f+x*1.071f;
        x=a;
        weight*=.55f;
    }
    return sum;
}

V sky(V d) {
    float u=smooth(-.015f,.66f,d.z), key=saturate(dot(d,sun));
    V c=mix(V(1.34f,1.57f,1.71f),V(.316f,.697f,1.19f),u);
    c+=V(2.48f,2.16f,1.65f)*pow(key,13.f);
    if(d.z>.04f) {
        float k=(d.z+.11f);
        float value=cloud(4.94f*d.x/k+37.f,7.52f*d.y/k-15.f);
        c=mix(c,V(1.89f,2.12f,2.36f),.64f*smooth(.48f,.74f,value)*smooth(.04f,.25f,d.z));
    }
    return c;
}
V panelSky(V p,V d) {
    float k=smooth(.37f,6.14f,p.z);
    float edge=smooth(.23f,.96f,abs(p.x)/7.19f);
    V c=mix(V(1.096f,1.36f,1.56f),V(.496f,.739f,1.021f),k);
    c+=V(.215f,.199f,.172f)*exp(-sq((p.z-3.17f)/1.42f));
    c+=V(1.62f,1.058f,.409f)*(edge*smooth(.09f,.85f,d.x));
    c+=V(.36f,.47f,.62f)*smooth(.46f,.91f,-d.x);
    c=mix(c,sky(d),.32f*edge);
    return c;
}

// 对每个顶点使用余弦加权半球积分。遮挡物按材质和距离近似一次漫反射。
V irradiance(const Scene& s,const Vertex& v,int count) {
    if(transparent(v.material) || emission(v.material)) return V(1.f);
    V n=v.n, p=v.p+n*(bias*2.25f);
    V tx=unit(cross(abs(n.z)>.92f?V(0,1,0):up,n)),ty=cross(n,tx);
    V result(0);
    for(int i=0;i<count;i++) {
        float t=(float(i)+.5f)/count;
        float a=float(i)*2.39996323f;
        V d=(tx*cos(a)+ty*sin(a))*sqrt(t)+n*sqrt(1.f-t);
        Hit h=s.intersect({p,d},true,15.f);
        Material m=s.material(h);
        V value;
        if(m==OUTSIDE) {
            float direct=pow(saturate(dot(d,sun)),5.f);
            value=V(1.09f,1.31f,1.54f)+V(1.72f,1.45f,1.07f)*direct;
        } else if(emission(m)) {
            value=m==ICE?V(1.45f,2.54f,3.1f):V(2.72f,2.83f,2.95f);
        } else {
            float bounce=.176f+.498f*(1.f-exp(-h.t*.84f));
            if(m==TERRAZZO) bounce+=.056f;
            if(m==GASKET || m==TITANIUM) bounce*=.63f;
            value=V(.95f,1.015f,1.095f)*bounce;
        }
        result+=value;
    }
    V fill=result/float(count);
    float bright=saturate(dot(n,sun));
    if(bright>.01f) {
        float visibility=0;
        for(int i=0;i<max(2,count/6);i++) {
            float a=float(i)*2.39996323f;
            float r=.185f*sqrt((float(i)+.5f)/max(2,count/6));
            V light=unit(sun+V(r*cos(a),r*sin(a),r*sin(a+1.37f)));
            Hit h=s.intersect({p,light},true,15.f);
            visibility+=float(h.face==-1);
        }
        fill+=V(.719f,.578f,.417f)*(bright*visibility/max(2,count/6));
    }
    return fill;
}

// 相邻面片只在同一材料的连续曲面内共享采样，消去宽阔缎面上的积分噪声。
void smoothIrradiance(Scene& scene) {
    struct Accumulator { V sum; float amount; };
    vector<Accumulator> cache(scene.verts.size());
    for(int pass=0;pass<4;pass++) {
        for(size_t i=0;i<scene.verts.size();i++)
            cache[i]={scene.verts[i].irradiance*1.67f,1.67f};
        auto share=[&](int a,int b) {
            const Vertex &u=scene.verts[a], &v=scene.verts[b];
            float weight=smooth(.937f,1.f,dot(u.n,v.n))*smooth(.31f,.032f,len(u.p-v.p));
            cache[a].sum+=v.irradiance*weight;
            cache[b].sum+=u.irradiance*weight;
            cache[a].amount+=weight;
            cache[b].amount+=weight;
        };
        for(const auto& t:scene.tris) {
            share(t.a,t.b);
            share(t.b,t.c);
            share(t.c,t.a);
        }
        for(size_t i=0;i<scene.verts.size();i++) scene.verts[i].irradiance=cache[i].sum/cache[i].amount;
    }
}

float aperture(V p) {
    V roof=p+sun*((5.76f-p.z)/sun.z);
    float r=sqrt(roof.x*roof.x+roof.y*roof.y);
    return smooth(4.90f,4.07f,r)*(1.f-.48f*exp(-sq((r-2.91f)/.3f)));
}

V airlight(const Ray& ray,float distance) {
    // 透过环形天窗的微弱光路散射。日照带随视线和建筑位置移动。
    float total=0;
    int steps=12;
    distance=min(distance,13.5f);
    for(int i=0;i<steps;i++) {
        V p=ray.at(distance*(i+.5f)/steps);
        total+=aperture(p)*smooth(6.22f,5.34f,p.z);
    }
    float phase=.27f+1.9f*pow(saturate(dot(ray.direction,sun)),3.f);
    return V(.039f,.036f,.028f)*(total*phase*distance/steps);
}

V polishedFloor(V p,float footprint) {
    float r=std::hypot(p.x,p.y);
    float perimeter=exp(-max(0.f,5.20f-r)*1.87f);
    float edge=exp(-max(0.f,5.20f-r)*15.1f);
    float a=std::atan2(p.x,p.y);
    float softLight=exp(-sq((p.x*.38f+p.y*.25f+.41f)/.95f));
    float direct=aperture(p);
    float pattern=(noise(p.x*1.7f,p.y*1.7f)-.5f)*.012f;
    V c=V(.688f,.824f,.961f)*(1.f-perimeter*.40f-edge*.25f+pattern)
        +V(.162f,.138f,.083f)*softLight+V(.536f,.449f,.33f)*direct;
    c+=V(.125f,.163f,.17f)*exp(-sq((5.025f-r)/.178f));
    // 细部拼缝在像素覆盖范围内平滑过渡。
    auto joint=[=](float distance,float width) {
        float scale=sqrt(sq(footprint*1.18f)+sq(width));
        return exp(-sq(distance/scale))*width/scale;
    };
    float radial=joint(r-4.727f,.005f)+joint(r-4.81f,.0023f);
    float dist=sin((a+pi/16.f)*8.f)*(r/8.f);
    radial+=joint(dist,.0034f)*smooth(2.15f,3.66f,r);
    return c*(1.f-.425f*radial);
}

V trace(const Scene& s,const Ray& ray,const Hit& hit,int depth=0,bool skipGlass=false) {
    if(hit.face==-1) return sky(ray.direction);
    if(hit.face==-2) return polishedFloor(ray.at(hit.t),.015f);
    Vertex v=s.sample(hit);
    V n=dot(v.n,ray.direction)>0?-v.n:v.n;
    V p=v.p,d=ray.direction;
    float facing=saturate(-dot(n,d));
    float grazing=pow(1.f-facing,4.f);
    V reflected=reflect(d,n);
    Material m=v.material;
    if(m==ICE) return V(2.61f,5.07f,7.8f);
    if(m==LIGHT) return V(6.1f,6.25f,6.49f);
    if(m==GASKET) return v.irradiance*V(.12f,.155f,.19f);
    if(transparent(m)) {
        V through;
        if(m==FROST) through=panelSky(p,d);
        else if(skipGlass || depth>1) through=sky(d);
        else {
            Ray transmission(p-n*bias*2.5f,d);
            through=trace(s,transmission,s.intersect(transmission,true),depth,true);
        }
        V shine=V(.65f,.88f,1.08f);
        if(depth<1) {
            Ray reflection(p+n*bias*2.5f,reflected);
            shine=trace(s,reflection,s.intersect(reflection),depth+1);
        }
        float k=m==GLASS?.22f:.012f*smooth(2.36f,6.88f,abs(p.x));
        return mix(through,shine,k+(.68f-k)*grazing)*(m==GLASS?V(.92f,.981f,1.f):V(1.f));
    }
    float ks=.182f, gloss=37.f;
    V diffuse(.903f,.928f,.946f);
    if(m==PORCELAIN) { ks=.12f; diffuse=V(.99f,.995f,1.f); }
    if(m==TITANIUM) { ks=.218f; gloss=63.f; diffuse=V(.205f,.272f,.349f); }
    if(m==ALUMINUM) { ks=.429f; gloss=132.f; diffuse=V(.457f,.539f,.609f); }
    if(m==CHROME) { ks=.83f; gloss=253.f; diffuse=V(.475f,.57f,.62f); }
    V light=v.irradiance*diffuse;
    if(m==PEARL) {
        float phase=2.15f*p.z+4.96f*facing+1.85f*noise(p.x,p.y);
        light=light*(V(1.f)+V(cos(phase),cos(phase+2.094f),cos(phase+4.188f))*.043f);
    }
    if((m==PEARL || m==PORCELAIN) && abs(n.z)>.93f && (p.z>5.02f || p.z<.3f)) {
        float angle=std::atan2(p.x,p.y);
        float joint=abs(cos(angle*10.f))*.55f;
        light=light*(1.f-.33f*exp(-sq(joint/.0046f)));
        if(p.z>6.225f && p.z<6.285f) light+=V(.24f,.28f,.331f);
    }
    float specular=pow(saturate(dot(reflected,sun)),gloss);
    ks=mix(ks,.66f,grazing);
    V reflection=mix(V(.68f,.755f,.826f),V(.816f,1.02f,1.14f),smooth(-.15f,.38f,reflected.z));
    if(depth==0) {
        V tx=unit(cross(abs(reflected.z)>.92f?V(0,1,0):up,reflected)),ty=cross(reflected,tx);
        float roughness=m==CHROME?.015f:m==ALUMINUM?.051f:.096f;
        V total(0);
        int count=m==CHROME?4:7;
        // 旋转各点的采样盘，避免高光沿半球采样方向产生平行虚影。
        float phase=hash(int(d.x*16384.f),int(d.z*16384.f))*2.f*pi;
        for(int i=0;i<count;i++) {
            float a=phase+i*2.39996323f;
            V delta=(tx*cos(a)+ty*sin(a))*(roughness*sqrt((i+.33f)/count));
            Ray r(p+n*bias*2.5f,unit(reflected+delta));
            total+=vmin(trace(s,r,s.intersect(r),depth+1),V(2.16f));
        }
        reflection=total/float(count);
    }
    return mix(light,reflection,ks)+V(1.95f,1.72f,1.47f)*specular;
}

struct Pixel { V direct, reflected; float amount; };
static_assert(sizeof(Pixel)==7*sizeof(float));
Pixel shoot(const Scene& s,float u,float v,int height) {
    Ray ray(camera,unit({u,lens,horizon-v}));
    Hit hit=s.intersect(ray);
    V glow=airlight(ray,hit.t);
    if(hit.face!=-2) return {trace(s,ray,hit)+glow,V(0.f),0.f};
    V p=ray.at(hit.t), d=reflect(ray.direction,up);
    Ray mirror(p+up*bias*2.f,d);
    float k=.173f+.332f*pow(1.f-d.z,5.f);
    V reflected=trace(s,mirror,s.intersect(mirror),1);
    return {polishedFloor(p,hit.t/(lens*height))+glow,vmin(reflected,V(2.1f)),k};
}

template<class F> void parallel(int threads,int count,F work) {
    vector<std::thread> workers;
    for(int j=0;j<threads;j++) workers.emplace_back([&,j]() {
        for(int i=j;i<count;i+=threads) work(i);
    });
    for(auto& worker:workers) worker.join();
}
} // namespace atrium

int main(int argc,char** argv) {
    using namespace atrium;
    if(argc!=7) {
        std::fprintf(stderr,"render <buffer> <width> <height> <samples-per-axis> <hemisphere-rays> <threads>\n");
        return 2;
    }
    const int w=std::atoi(argv[2]),h=std::atoi(argv[3]),ss=std::atoi(argv[4]);
    const int ao=std::atoi(argv[5]),threads=std::clamp(std::atoi(argv[6]),1,4);
    if(w<16 || h<16 || ss<1 || ao<1) return 2;
    auto stamp=std::chrono::steady_clock::now();
    auto log=[&](const char* stage) {
        float elapsed=std::chrono::duration<float>(std::chrono::steady_clock::now()-stamp).count();
        std::fprintf(stderr,"%6.2fs %s\n",elapsed,stage);
    };
    Scene scene;
    pavilion(scene);
    log("Geometry and BVH ready");
    parallel(threads,int(scene.verts.size()),[&](int i) {
        auto& v=scene.verts[i];
        v.irradiance=irradiance(scene,v,ao);
    });
    smoothIrradiance(scene);
    log("Diffuse lighting ready");
    vector<Pixel> image(size_t(w)*h);
    parallel(threads,h,[&](int y) {
        for(int x=0;x<w;x++) {
            Pixel pix{V(0),V(0),0};
            for(int j=0;j<ss;j++) for(int i=0;i<ss;i++) {
                float u=(float(x)+(i+.5f)/ss-.5f*w)/h;
                float v=(float(y)+(j+.5f)/ss)/h;
                Pixel p=shoot(scene,u,v,h*ss);
                pix.direct+=p.direct*(1.f-p.amount);
                pix.reflected+=p.reflected*p.amount;
                pix.amount+=p.amount;
            }
            image[size_t(y)*w+x]={pix.direct/float(ss*ss),pix.reflected/float(ss*ss),pix.amount/float(ss*ss)};
        }
    });
    log("Image sampled");
    std::ofstream file(argv[1],std::ios::binary);
    file.write(reinterpret_cast<const char*>(image.data()),image.size()*sizeof(Pixel));
    return file ? 0 : 1;
}
