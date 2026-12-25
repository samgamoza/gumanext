"use client";

import { useEffect, useRef } from "react";

const VERTEX = "attribute vec2 at;void main(){gl_Position=vec4(at,0.,1.);}";

// GumaNext as a gateway: a hall of arches with light at the far end, and AI agents going through it, some in with a
// question and some out with an answer. Every pixel works out where its ray meets the hall, so there is no geometry.
// public/brand/gateway.webp and gateway-tall.webp are stills of this picture (t = 20).
const GATEWAY = `precision highp float;
uniform vec2 res; uniform vec2 lamp; uniform float t;
float hash(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
const float A=.46, B=.38, H=.22; // the arch: half its width, the floor below the eye, where the curve starts
void main(){
  float asp=res.x/res.y; bool tall=asp<1.;
  vec2 p=(gl_FragCoord.xy/res-(tall?vec2(.5,.80):vec2(.755,.47)))*vec2(asp,1.); if(tall) p*=1.75;
  p-=lamp*.10;
  float len=max(length(p),1e-4); vec2 u=p/len; float ax=max(abs(u.x),1e-4);
  // How far this ray goes before it meets the arch, and so how deep in the hall the pixel lies.
  float wall=A/ax, r;
  if(u.y<0.) r=min(wall,B/-u.y);
  else r=wall*u.y<=H?wall:u.y*H+sqrt(max(u.y*u.y*H*H-H*H+A*A,0.));
  float s=len/r, z=1.35/s; vec2 q=u*r;
  bool ground=u.y<0.&&B/-u.y<=wall;
  // Where along the arch: out from the middle of the floor, up the wall, over the top.
  float side=sign(u.x), along=ground?abs(q.x):(q.y<=H?A+q.y+B:A+B+H+A*atan(q.y-H,abs(q.x)));
  float Z=z+t*.07, px=1.35/(s*s)/(r*res.y)*(tall?1.75:1.);  // one pixel, measured in depth
  float haze=exp(-z*.12), near=smoothstep(.03,.20,s), front=1.-.72*smoothstep(.85,1.7,s);

  vec3 c=mix(vec3(.004,.020,.085),vec3(.008,.075,.29),exp(-len*1.7));
  float f0=fract(Z), rib=.17; // each arch is a solid rib: a lit front edge, then its inner face falling into shade
  if(!ground){
    float face=smoothstep(rib+px,rib-px,f0);
    c+=vec3(.015,.13,.46)*face*(1.-f0/rib*.65)*haze*near*.95*front;
    float up=smoothstep(.1,1.3,along);
    c+=vec3(.006,.050,.19)*(1.-face)*(.35+.65*hash(vec2(floor(Z),7.)))*(1.-up*.5)*haze*near; // the glass between them
    c+=vec3(.05,.24,.70)*exp(-abs(f0-rib)*16.)*(1.-face)*.30*haze*near;
  }
  float d=min(f0,1.-f0), edge=smoothstep(px*1.5+.006,px*.3,d);
  c+=(vec3(.52,.79,1.)*edge*.95+vec3(.03,.22,.72)*exp(-d*14.)*.42)*haze*(ground?.13:1.)*smoothstep(.0,.12,s)*front;

  // The agents: small lights, some going in with a question, some coming out with an answer.
  float w=.058, lane=along/w, id=floor(lane), h=hash(vec2(id*side,3.1));
  if(h>.56){
    float go=hash(vec2(id,side*9.))>.42?1.:-1., pace=.10+.20*hash(vec2(id*1.7,side+5.)), every=.15*(.7+h);
    float f=fract(z*every+go*t*pace+h*37.); if(go<0.) f=1.-f;
    float x=(fract(lane)-.5)*w, back=f/every, ahead=(1.-f)/every, gap=min(back,ahead);
    float size=.0048+.0022*h, tail=exp(-back*1.25)*smoothstep(0.,.05,back);
    vec3 tint=go>0.?vec3(.62,.89,1.):vec3(.18,.50,1.);
    float soft=1.-4.*x*x/(w*w); soft*=soft; // nothing may reach the next lane
    float line=exp(-x*x/(size*size*.42)), halo=exp(-x*x/(size*size*16.));
    float spark=exp(-(x*x+gap*gap*.012)/(size*size*1.6)), bloom=exp(-(x*x+gap*gap*.012)/(size*size*30.));
    c+=(tint*(line*tail*.95+halo*tail*.13*soft)+mix(tint,vec3(1.),.75)*spark*1.7+tint*bloom*.40*soft)*haze*near*front;
    c+=vec3(.03,.18,.55)*line*.16*haze*near*front; // its path, faintly there before and after
  }
  // What the hall opens on to, and its light along the polished floor.
  float shine=exp(-len*6.5);
  c+=vec3(.10,.42,1.)*shine*.60+vec3(.42,.78,1.)*exp(-len*17.)*.95;
  c+=mix(vec3(.62,.88,1.),vec3(1.),clamp(.5+q.y*.9,0.,1.))*smoothstep(.108,.060,s)*1.15;
  if(ground){ float wide=abs(q.x)/(.16+.10*s); c+=vec3(.20,.56,1.)*exp(-wide*wide)*exp(-s*1.9)*.62+vec3(.02,.12,.42)*exp(-wide*.5)*exp(-s)*.5; }
  c=c/(1.+.30*c); c=pow(max(c,0.),vec3(.90));
  c+=(hash(gl_FragCoord.xy)-.5)*.010;
  gl_FragColor=vec4(c,1.);
}`;

function program(gl: WebGLRenderingContext) {
  const made = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, GATEWAY]] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(made, shader);
  }
  gl.linkProgram(made);
  return gl.getProgramParameter(made, gl.LINK_STATUS) ? made : null;
}

/** The gateway, drawn live behind its parent's content and moving slowly. Decoration only. Give the parent `.gateway`:
 *  the same picture held still, which is what shows without WebGL, with reduced motion and until this starts. */
export function Gateway() {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const el = canvas.current!, box = el.parentElement!;
    const gl = el.getContext("webgl", { alpha: false, antialias: false, powerPreference: "low-power" });
    const prog = gl && program(gl);
    if (!gl || !prog) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)");
    const at = (name: string) => gl.getUniformLocation(prog, name);
    const u = { res: at("res"), lamp: at("lamp"), t: at("t") };
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(gl.getAttribLocation(prog, "at"));
    gl.vertexAttribPointer(gl.getAttribLocation(prog, "at"), 2, gl.FLOAT, false, 0, 0);

    let frame = 0, last = 0, clock = 20, seen = false, slow = 0, detail = 1;
    const lamp = [0, 0], goal = [0, 0]; // the lamp leans a little towards the pointer

    const measure = () => {
      const scale = Math.min(window.devicePixelRatio || 1, 1.5) * detail;
      el.width = Math.max(1, Math.round(box.clientWidth * scale));
      el.height = Math.max(1, Math.round(box.clientHeight * scale));
      gl.viewport(0, 0, el.width, el.height);
    };
    const tick = (time: number) => {
      frame = requestAnimationFrame(tick);
      // A machine that cannot keep up gets a softer picture, not a jerky one.
      if (last && time - last > 34) slow++; else slow = Math.max(0, slow - 0.5);
      const step = last ? Math.min(0.05, (time - last) / 1000) : 0;
      last = time;
      if (slow > 24 && detail > 0.4) { detail *= 0.7; slow = 0; measure(); }
      clock += step;
      for (const i of [0, 1]) lamp[i] += (goal[i] - lamp[i]) * Math.min(1, step * 1.6);
      gl.uniform2f(u.res, el.width, el.height);
      gl.uniform2f(u.lamp, lamp[0], lamp[1]);
      gl.uniform1f(u.t, clock);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      el.style.opacity = "1";
    };
    const run = () => {
      cancelAnimationFrame(frame);
      last = 0;
      if (still.matches) el.style.opacity = "0";
      else if (seen && !document.hidden) frame = requestAnimationFrame(tick);
    };
    const lean = (e: PointerEvent) => {
      if (!seen || e.pointerType !== "mouse") return;
      const b = box.getBoundingClientRect();
      goal[0] = ((e.clientX - b.left) / b.width - 0.5) * 0.24;
      goal[1] = (0.5 - (e.clientY - b.top) / b.height) * 0.24;
    };
    const lost = (e: Event) => { e.preventDefault(); cancelAnimationFrame(frame); el.style.opacity = "0"; };

    const size = new ResizeObserver(measure);
    const sight = new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; run(); });
    size.observe(box);
    sight.observe(box);
    el.addEventListener("webglcontextlost", lost);
    window.addEventListener("pointermove", lean, { passive: true });
    document.addEventListener("visibilitychange", run);
    still.addEventListener("change", run);
    return () => {
      cancelAnimationFrame(frame);
      size.disconnect();
      sight.disconnect();
      el.removeEventListener("webglcontextlost", lost);
      window.removeEventListener("pointermove", lean);
      document.removeEventListener("visibilitychange", run);
      still.removeEventListener("change", run);
    };
  }, []);

  return <canvas ref={canvas} aria-hidden="true" style={{ opacity: 0 }} className="absolute inset-0 size-full transition-opacity duration-1000" />;
}
