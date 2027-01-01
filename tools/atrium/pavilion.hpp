// 结构全部用旋转截面、变截面拱肋和玻璃幕墙搭建。
#pragma once
#include "tracer.hpp"
namespace atrium {

// 剖面里相邻的控制点定义一圈板材、圆角或灯带。
struct Profile {
    Scene& scene;
    float r, z;
    int segments=384;

    void line(float r1,float z1,Material m,int cuts=1) {
        scene.surface(m,segments,cuts,[=,this](float u,float v) {
            return polar((u-.5f)*2*pi,mix(r,r1,v),mix(z,z1,v));
        });
        r=r1;
        z=z1;
    }
    void arc(float dr,float dz,float angle0,float angle1,Material m,int cuts=6) {
        float r0=r-dr*cos(angle0*deg), z0=z-dz*sin(angle0*deg);
        scene.surface(m,segments,cuts,[=](float u,float v) {
            float a=mix(angle0,angle1,v)*deg;
            return polar((u-.5f)*2*pi,r0+dr*cos(a),z0+dz*sin(a));
        });
        r=r0+dr*cos(angle1*deg);
        z=z0+dz*sin(angle1*deg);
    }
};

inline void roof(Scene& s) {
    Profile soffit{s,7.4f,5.17f};
    soffit.line(6.85f,5.17f,PORCELAIN);
    soffit.line(6.85f,5.19f,ALUMINUM);
    soffit.line(6.81f,5.19f,LIGHT);
    soffit.line(6.81f,5.14f,TITANIUM);
    soffit.arc(.12f,.1f,0,-90,PEARL);
    soffit.line(6.18f,5.04f,PEARL,8);
    soffit.line(6.17f,5.04f,TITANIUM);
    soffit.line(5.64f,5.04f,PEARL,8);
    soffit.arc(.14f,.092f,-90,-180,PEARL);
    soffit.line(5.5f,5.145f,ALUMINUM);
    soffit.line(5.482f,5.152f,CHROME);
    soffit.line(5.44f,5.152f,ICE);
    soffit.line(5.416f,5.152f,CHROME);
    soffit.line(5.416f,5.246f,GASKET);
    soffit.line(5.22f,5.246f,TITANIUM,4);
    soffit.line(5.22f,5.105f,ALUMINUM);
    soffit.arc(.09f,.08f,0,-90,PORCELAIN);
    soffit.line(4.87f,5.025f,PORCELAIN,6);
    soffit.line(4.852f,5.025f,ALUMINUM);
    soffit.line(4.68f,5.025f,PORCELAIN,3);
    soffit.arc(.19f,.18f,-90,-180,PORCELAIN);
    soffit.line(4.49f,5.23f,CHROME);
    soffit.line(4.49f,5.246f,ICE);
    soffit.line(4.49f,5.263f,ALUMINUM);
    soffit.line(4.49f,5.485f,PEARL,5);
    soffit.arc(.07f,.07f,180,90,PEARL);
    soffit.line(4.82f,5.555f,PEARL);
    soffit.line(6.97f,5.555f,PEARL);

    Profile skylight{s,4.54f,5.55f};
    skylight.line(4.54f,5.59f,ALUMINUM);
    skylight.line(4.54f,5.62f,CHROME);
    skylight.line(4.54f,5.942f,GLASS);
    skylight.line(4.54f,5.954f,TITANIUM);
    skylight.line(4.54f,5.978f,ALUMINUM);
    skylight.line(4.54f,5.989f,CHROME);
    skylight.line(4.54f,5.998f,PORCELAIN);
    for(int i=0;i<12;i++) {
        float az=(i+.5f)*30*deg;
        s.surface(ALUMINUM,1,2,[=](float u,float v) {
            return polar(az+(u-.5f)*.0026f,4.531f,mix(5.59f,5.981f,v));
        });
    }

    Profile crown{s,3.23f,5.66f};
    crown.line(3.23f,5.485f,ALUMINUM);
    crown.arc(.06f,.055f,0,-90,ALUMINUM);
    crown.line(3.125f,5.43f,TITANIUM);
    crown.line(3.06f,5.43f,LIGHT);
    crown.line(3.046f,5.43f,CHROME);
    crown.line(2.975f,5.43f,PEARL);
    crown.arc(.055f,.055f,-90,-180,PEARL);
    crown.line(2.92f,5.54f,ALUMINUM);
    crown.line(2.92f,5.56f,ICE);
    crown.line(2.92f,5.65f,ALUMINUM);
    crown.line(3.23f,5.66f,PEARL);
}

// 椭圆截面的屋脊从天窗檐口向顶部拱起，拼接处有一圈铝合金收边。
inline void skylightRib(Scene& s, float theta, float width) {
    auto section = [&](float a,float b,float ha,float hb,Material m,int n=2) {
        s.surface(m,n,54,[=](float u,float v) {
            float t=v*1.295f;
            float r=5.79f*cos(t), z=5.55f+3.77f*sin(t);
            float w=width*(.64f+.36f*cos(t));
            float h=mix(ha,hb,u);
            return polar(theta,r+h*cos(t),z+h*sin(t))+tangent(theta)*(w*mix(a,b,u));
        });
    };
    section(-1,-1,.36f,.03f,ALUMINUM,4);
    section(-1,-.92f,.03f,0,CHROME);
    section(-.92f,-.78f,0,0,PORCELAIN);
    section(-.78f,-.71f,0,0,TITANIUM);
    section(-.71f,.71f,0,0,PEARL,5);
    section(.71f,.78f,0,0,TITANIUM);
    section(.78f,.92f,0,0,PORCELAIN);
    section(.92f,1,0,.03f,CHROME);
    section(1,1,.03f,.36f,ALUMINUM,4);
    section(1,-1,.36f,.36f,PORCELAIN);
}

inline void buttress(Scene& s,float angle,float r0,float scale=1.f) {
    auto beam = [&](float a,float b,float ra,float rb,Material m,int n=2) {
        s.surface(m,n,112,[=](float u,float v) {
            // 支柱在穹顶和地面处渐宽，与承重环相接。
            float t=.5f-.5f*cos(pi*v);
            float y=2.f*t-1.f;
            float fan=pow(abs(y),3.f);
            float w=scale*(.475f+(1.16f+.13f*y)*pow(abs(y),2.70f)+.82f*pow(fan,4.f)
                +.48f*pow(fan,20.f));
            float q=mix(a,b,u);
            float r=r0+mix(ra,rb,u)-(.32f-.12f*y)*y*y;
            if(abs(a)<=.88f && abs(b)<=.88f) r-=.15f*(.7744f-q*q);
            float z=mix(.235f,5.102f,t);
            return polar(angle+q*w/r0,r,z);
        });
    };
    beam(-1.06f,-1.06f,.83f,.69f,PORCELAIN);
    beam(-1.06f,-1.19f,.69f,.59f,ALUMINUM);
    beam(-1.19f,-1.19f,.59f,.5f,PORCELAIN);
    beam(-1.19f,-1.11f,.5f,.45f,PORCELAIN);
    beam(-1.11f,-1.11f,.45f,.42f,CHROME);
    beam(-1.11f,-1.11f,.42f,.39f,ICE);
    beam(-1.11f,-1.11f,.39f,.34f,TITANIUM);
    beam(-1.11f,-1.08f,.34f,.12f,PORCELAIN,4);
    beam(-1.08f,-1.06f,.12f,.065f,PORCELAIN);
    beam(-1.06f,-1.f,.065f,.025f,PEARL);
    beam(-1.f,-.88f,.025f,0,PEARL);
    beam(-.88f,-.73f,0,0,ALUMINUM);
    beam(-.73f,-.68f,0,0,TITANIUM);
    beam(-.68f,-.64f,0,0,ICE);
    beam(-.64f,.64f,0,0,PEARL,14);
    beam(.64f,.68f,0,0,ICE);
    beam(.68f,.73f,0,0,TITANIUM);
    beam(.73f,.88f,0,0,ALUMINUM);
    beam(.88f,1.f,0,.025f,PEARL);
    beam(1.f,1.06f,.025f,.065f,PEARL);
    beam(1.06f,1.08f,.065f,.12f,PORCELAIN);
    beam(1.08f,1.11f,.12f,.34f,PORCELAIN,4);
    beam(1.11f,1.11f,.34f,.39f,TITANIUM);
    beam(1.11f,1.11f,.39f,.42f,ICE);
    beam(1.11f,1.11f,.42f,.45f,CHROME);
    beam(1.11f,1.19f,.45f,.5f,PORCELAIN);
    beam(1.19f,1.19f,.5f,.59f,PORCELAIN);
    beam(1.19f,1.06f,.59f,.69f,ALUMINUM);
    beam(1.06f,1.06f,.69f,.83f,PORCELAIN);
}

// 两翼承托长跨环梁，面板沿下弦弧线渐收。w 是弦法向的距离。
inline void wing(Scene& s,float side) {
    auto piece = [&](float ra,float rb,float wa,float wb,Material m,int cuts=2) {
        s.surface(m,cuts,112,[=](float u,float v) {
            float a=v*pi*.5f;
            float z=.179f+4.917f*pow(1.f-cos(a),1.12f);
            float width=.48f+.12f*cos(2.f*a)+.65f*sq(sin(2.f*a));
            float w=mix(wa,wb,u)*width;
            float angle=(53.5f+35.5f*sin(a))*deg + w*sin(a)/6.2f;
            float r=mix(ra,rb,u)-.148f*sin(a*2.f);
            return polar(side*angle,r,z-w*cos(a));
        },side<0);
    };
    piece(6.64f,6.36f,-.14f,-.14f,PORCELAIN,4);
    piece(6.36f,6.345f,-.14f,-.14f,CHROME);
    piece(6.345f,6.317f,-.14f,-.14f,LIGHT);
    piece(6.317f,6.29f,-.14f,-.14f,ALUMINUM);
    piece(6.29f,6.225f,-.14f,-.14f,PORCELAIN);
    piece(6.225f,6.189f,-.14f,-.121f,PORCELAIN);
    piece(6.189f,6.156f,-.121f,-.07f,PORCELAIN);
    piece(6.156f,6.126f,-.07f,.24f,PEARL,5);
    piece(6.126f,6.14f,.24f,.295f,ALUMINUM);
    piece(6.14f,6.17f,.295f,.31f,CHROME);
    piece(6.17f,6.545f,.31f,.31f,ALUMINUM,5);
    piece(6.545f,6.64f,.31f,.28f,TITANIUM);
    piece(6.64f,6.64f,.28f,-.14f,PEARL,3);
}

inline void mullion(Scene& s,float side) {
    auto strip=[&](float ra,float rb,float wa,float wb,Material m) {
        s.surface(m,2,96,[=](float u,float v) {
            float t=.5f-.5f*cos(v*pi);
            float q=2.f*t-1.f;
            float angle=(54.f+13.f*q*q+6.f*pow(q,10.f))*deg;
            float r=mix(ra,rb,u);
            return polar((angle+mix(wa,wb,u)/r)*side,r,.275f+4.94f*t);
        },side<0);
    };
    strip(7.16f,7.084f,-.072f,-.072f,PORCELAIN);
    strip(7.084f,7.039f,-.072f,-.052f,ALUMINUM);
    strip(7.039f,7.029f,-.052f,-.036f,CHROME);
    strip(7.029f,7.029f,-.036f,.036f,PORCELAIN);
    strip(7.029f,7.039f,.036f,.052f,CHROME);
    strip(7.039f,7.084f,.052f,.072f,ALUMINUM);
    strip(7.084f,7.16f,.072f,.072f,PEARL);
}

inline void windowWall(Scene& s) {
    Profile wall{s,7.184f,.24f};
    wall.line(7.184f,.338f,ALUMINUM);
    wall.line(7.184f,.354f,CHROME);
    wall.line(7.184f,5.025f,FROST);
    wall.line(7.184f,5.041f,ALUMINUM);
    wall.line(7.184f,5.07f,PEARL);
    wall.line(7.184f,5.08f,CHROME);
    wall.line(7.184f,5.225f,ALUMINUM);
    for(float az : {-135.f,-45.f,45.f,135.f}) buttress(s,az*deg,6.435f);
    for(int i=0;i<6;i++) skylightRib(s,(i+.5f)*60*deg,.322f);
    wing(s,1);
    wing(s,-1);
    mullion(s,1);
    mullion(s,-1);
}

inline void terrace(Scene& s) {
    Profile base{s,5.2f,-.006f};
    base.line(5.2f,.043f,TITANIUM);
    base.line(5.2f,.055f,CHROME);
    base.line(5.2f,.078f,LIGHT);
    base.line(5.18f,.078f,ALUMINUM);
    base.line(5.18f,.101f,PORCELAIN);
    base.arc(.036f,.036f,180,90,PORCELAIN);
    base.line(5.63f,.137f,PORCELAIN,6);
    base.line(5.64f,.137f,ALUMINUM);
    base.line(5.726f,.137f,PORCELAIN);
    base.line(5.726f,.184f,TITANIUM);
    base.line(5.726f,.195f,CHROME);
    base.line(5.726f,.218f,ICE);
    base.line(5.698f,.218f,ALUMINUM);
    base.line(5.698f,.234f,PORCELAIN);
    base.arc(.039f,.039f,180,90,PORCELAIN);
    base.line(6.704f,.273f,PEARL,14);
    base.line(6.735f,.273f,TITANIUM);
    base.line(6.955f,.273f,PEARL,4);
    base.arc(.12f,.09f,-90,0,PEARL);
    base.line(7.075f,.379f,ALUMINUM);
    base.line(7.227f,.379f,PEARL);
}
inline void pavilion(Scene& s) {
    roof(s);
    windowWall(s);
    terrace(s);
    // 净高按照拱顶半径作微调，外檐向上收拢。
    for(auto& v:s.verts) {
        float r=std::hypot(v.p.x,v.p.y);
        float height=.512f+.602f*smooth(4.6f,7.4f,r);
        float k=smooth(.3f,5.1f,v.p.z);
        float dr=.602f*6.f*saturate((r-4.6f)/2.8f)*saturate((7.4f-r)/2.8f)/2.8f;
        float dz=height*6.f*saturate((v.p.z-.3f)/4.8f)*saturate((5.1f-v.p.z)/4.8f)/4.8f;
        // 法向量随非刚性变换按逆转置同步更新。
        float nz=v.n.z/(1.f+dz);
        v.n=unit(V(v.n.x,v.n.y,nz)-V(v.p.x,v.p.y,0)*(nz*k*dr/r));
        v.p.z+=height*k;
    }
    for(auto& t:s.tris) t.centroid=(s.verts[t.a].p+s.verts[t.b].p+s.verts[t.c].p)/3.f;
    s.build();
}
} // namespace atrium
