// ALTER EGO 中庭。右手坐标系，XYZ 分别朝右、向远处、向上，单位米。
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>

namespace atrium {
using std::abs;
using std::cos;
using std::exp;
using std::max;
using std::min;
using std::pow;
using std::sin;
using std::sqrt;
using std::vector;

constexpr float pi = 3.14159265f, deg = pi / 180.f;
constexpr float farPlane = 1000.f;
constexpr float bias = 0.00045f;

inline float saturate(float x) { return std::clamp(x, 0.f, 1.f); }
inline float smooth(float a, float b, float x) {
    float t = saturate((x-a)/(b-a));
    return t*t*(3.f-2.f*t);
}
inline float sq(float x) { return x*x; }
template<class T> inline T mix(T a,T b,float t) { return a+(b-a)*t; }

struct V {
    float x, y, z;
    V() = default;
    constexpr V(float x, float y, float z) : x(x),y(y),z(z) {}
    explicit constexpr V(float s) : x(s),y(s),z(s) {}
    float operator[](int k) const { return k == 0 ? x : k == 1 ? y : z; }
    V operator-() const { return {-x,-y,-z}; }
    V operator+(V b) const { return {x+b.x,y+b.y,z+b.z}; }
    V operator-(V b) const { return {x-b.x,y-b.y,z-b.z}; }
    V operator*(V b) const { return {x*b.x,y*b.y,z*b.z}; }
    V operator*(float s) const { return {x*s,y*s,z*s}; }
    V operator/(float s) const { return *this*(1.f/s); }
    V& operator+=(V b) { return *this=*this+b; }
};
constexpr V up(0,0,1);
inline V vmin(V a,V b) { return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)}; }
inline V vmax(V a,V b) { return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)}; }
inline float dot(V a,V b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
inline V cross(V a,V b) { return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x}; }
inline float len(V a) { return sqrt(dot(a,a)); }
inline V unit(V a) { return a / max(1.e-12f,len(a)); }
inline V reflect(V d,V n) { return d - n*(2.f*dot(d,n)); }
inline V polar(float a, float r, float z) { return {sin(a)*r,cos(a)*r,z}; }
inline V tangent(float a) { return {cos(a),-sin(a),0}; }

enum Material : int {
    PEARL, PORCELAIN, TITANIUM, ALUMINUM, CHROME, GASKET,
    ICE, LIGHT, GLASS, FROST, TERRAZZO, OUTSIDE
};
inline bool transparent(Material m) { return m==GLASS || m==FROST; }
inline bool emission(Material m) { return m==LIGHT || m==ICE; }
struct Vertex {
    V p, n, irradiance;
    Material material;
};
struct Triangle {
    int a,b,c;
    V centroid;
};
struct Ray {
    V origin, direction, inv;
    Ray(V o,V d) : origin(o),direction(d) {
        auto rcp = [](float x) { return std::abs(x)<1.e-12f?1.e12f:1.f/x; };
        inv = {rcp(d.x),rcp(d.y),rcp(d.z)};
    }
    V at(float t) const { return origin + direction*t; }
};
struct Hit {
    float t = farPlane, u = 0, v = 0;
    int face = -1;
};
struct Box {
    V lo=V(farPlane), hi=V(-farPlane);
    void add(V p) { lo=vmin(lo,p); hi=vmax(hi,p); }
    void add(const Box& b) { lo=vmin(lo,b.lo); hi=vmax(hi,b.hi); }
    float area() const { V x=hi-lo; return x.x*x.y+x.x*x.z+x.y*x.z; }
    bool intersects(const Ray& r,float end) const {
        V a=(lo-r.origin)*r.inv, b=(hi-r.origin)*r.inv;
        V near=vmin(a,b), far=vmax(a,b);
        float t0=max(max(near.x,near.y),max(near.z,bias));
        float t1=min(min(far.x,far.y),min(far.z,end));
        return t0<=t1;
    }
};
struct Node {
    Box box;
    int first=-1,count=0,axis=0,child=0;
};

// 三角面按表面积代价分桶。透光表面不参与间接照度和遮挡计算。
struct Scene {
    vector<Vertex> verts;
    vector<Triangle> tris;
    vector<Node> tree;

    void triangle(int a,int b,int c) {
        V p=verts[a].p,q=verts[b].p,r=verts[c].p;
        if(len(cross(q-p,r-p))>1.e-11f) tris.push_back({a,b,c,(p+q+r)/3.f});
    }
    template<class F>
    void surface(Material m,int nx,int ny,F pos,bool reverse=false) {
        int offset=static_cast<int>(verts.size());
        for(int j=0;j<=ny;j++) for(int i=0;i<=nx;i++) {
            float x=float(i)/nx, y=float(j)/ny;
            constexpr float eps=.0006f;
            V dx=pos(min(x+eps,1.f),y)-pos(max(0.f,x-eps),y);
            V dy=pos(x,min(1.f,y+eps))-pos(x,max(0.f,y-eps));
            V n=unit(reverse?cross(dy,dx):cross(dx,dy));
            verts.push_back({pos(x,y),n,V(0),m});
            if(i && j) {
                int c=offset+j*(nx+1)+i, a=c-(nx+2);
                triangle(a,a+1,c);
                triangle(a,c,c-1);
            }
        }
    }
    void extend(Box& box,const Triangle& tri) const {
        box.add(verts[tri.a].p);
        box.add(verts[tri.b].p);
        box.add(verts[tri.c].p);
    }
    void split(int idx,int begin,int end) {
        Box bounds, centers;
        for(int i=begin;i<end;i++) {
            extend(bounds,tris[i]);
            centers.add(tris[i].centroid);
        }
        tree[idx].box=bounds;
        tree[idx].first=begin;
        int n=end-begin;
        if(n<=6) { tree[idx].count=n; return; }
        constexpr int B=10;
        struct Bin { Box box; int count=0; };
        float cost=farPlane*farPlane*farPlane, plane=0;
        int best=-1;
        for(int axis=0;axis<3;axis++) {
            float l=centers.lo[axis], range=centers.hi[axis]-l;
            if(range<1.e-6f) continue;
            Bin bins[B];
            float scale=B/range;
            for(int i=begin;i<end;i++) {
                int b=std::clamp(int((tris[i].centroid[axis]-l)*scale),0,B-1);
                bins[b].count++;
                extend(bins[b].box,tris[i]);
            }
            float costs[B-1];
            Box left,right;
            int count=0;
            for(int i=0;i<B-1;i++) {
                left.add(bins[i].box);
                count+=bins[i].count;
                costs[i]=left.area()*count;
            }
            count=0;
            for(int i=B-1;i>0;i--) {
                right.add(bins[i].box);
                count+=bins[i].count;
                float value=costs[i-1]+right.area()*count;
                if(value<cost) { cost=value; best=axis; plane=l+range*float(i)/B; }
            }
        }
        if(best<0) { tree[idx].count=n; return; }
        int mid=static_cast<int>(std::partition(tris.begin()+begin,tris.begin()+end,
             [=](const Triangle& t) { return t.centroid[best]<plane; })-tris.begin());
        if(mid<=begin || mid>=end) mid=begin+n/2;
        int child=static_cast<int>(tree.size());
        tree[idx].axis=best;
        tree[idx].child=child;
        tree.resize(child+2);
        split(child,begin,mid);
        split(child+1,mid,end);
    }
    void build() {
        tree.resize(1);
        split(0,0,static_cast<int>(tris.size()));
    }
    Hit intersect(const Ray& ray,bool skipGlass=false,float end=farPlane) const {
        Hit h;
        h.t=end;
        if(ray.direction.z<-.00001f) {
            float t=-ray.origin.z/ray.direction.z;
            if(t>bias && t<h.t) { h.face=-2; h.t=t; }
        }
        int stack[96],top=0;
        stack[top++]=0;
        while(top) {
            const auto& node=tree[stack[--top]];
            if(!node.box.intersects(ray,h.t)) continue;
            if(!node.count) {
                bool neg=ray.direction[node.axis]<0;
                stack[top++]=node.child+!neg;
                stack[top++]=node.child+neg;
                continue;
            }
            for(int i=node.first;i<node.first+node.count;i++) {
                const auto& tri=tris[i];
                const auto& a=verts[tri.a];
                if(skipGlass && transparent(a.material)) continue;
                V e1=verts[tri.b].p-a.p, e2=verts[tri.c].p-a.p;
                V p=cross(ray.direction,e2);
                float determinant=dot(e1,p);
                if(abs(determinant)<1.e-10f) continue;
                float inv=1.f/determinant;
                V r=ray.origin-a.p;
                float u=dot(r,p)*inv;
                if(u<-.00001f || u>1.00001f) continue;
                V q=cross(r,e1);
                float v=dot(ray.direction,q)*inv;
                if(v<-.00001f || u+v>1.00001f) continue;
                float t=dot(e2,q)*inv;
                if(t>bias && t<h.t) h={t,u,v,i};
            }
        }
        return h;
    }
    Material material(const Hit& h) const {
        if(h.face<0) return h.face==-2 ? TERRAZZO : OUTSIDE;
        return verts[tris[h.face].a].material;
    }
    Vertex sample(const Hit& h) const {
        const auto& face=tris[h.face];
        const Vertex &a=verts[face.a],&b=verts[face.b],&c=verts[face.c];
        float w=1.f-h.u-h.v;
        return {a.p*w+b.p*h.u+c.p*h.v,unit(a.n*w+b.n*h.u+c.n*h.v),
           a.irradiance*w+b.irradiance*h.u+c.irradiance*h.v,a.material};
    }
};
} // namespace atrium
