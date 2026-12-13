// Original animated elevation of a transmission corridor. The static wirework is cached.
(() => {
  const canvas=document.getElementById('power-grid'), toggle=document.getElementById('motion');
  const ctx=canvas.getContext('2d'), base=document.createElement('canvas');
  const pen=base.getContext('2d');
  let w,h,scale,frame,visible=false,paused=false,time=0,last=0;
  let wires=[];
  function path(points,color,width){
    pen.strokeStyle=color;pen.lineWidth=width;pen.beginPath();
    points.forEach(([x,y],i)=>i?pen.lineTo(x,y):pen.moveTo(x,y));pen.stroke();
  }
  function pylon(x,foot,size,alpha) {
    pen.save();pen.translate(x,foot-size);pen.scale(size,size);
    const ink=`rgba(158,113,43,${alpha})`;
    const stroke=(pts,weight=1)=>path(pts,ink,weight*.003);
    const levels=[[0,.009],[.07,.049],[.2,.041],[.34,.034],[.45,.039],[.55,.053],[.67,.076],[.82,.114],[1,.174]];
    for(const sign of [-1,1]){
      stroke(levels.map(([y,r])=>[sign*r,y]),1.45);
      for(let j=1;j<levels.length;j++){
        const [ya,ra]=levels[j-1], [yb,rb]=levels[j];
        stroke([[ra*sign,ya],[-rb*sign,yb]]);
        stroke([[-ra,ya],[ra,ya]]);
        if(j>=5)stroke([[ra*sign,ya],[rb*sign,yb],[0,(yb+ya)/2]],.7);
      }
      for(const [i,len] of [[1,.16],[2,.215],[3,.245]]){
        const [y,r]=levels[i];
        stroke([[r*sign,y-.048],[sign*len,y],[r*sign,y+.013],[0,y]],1.2);
        stroke([[sign*len,y],[sign*len,y+.034]]);
        for(let b=0;b<4;b++)stroke([[sign*len-.006,y+.006+b*.007],[sign*len+.006,y+.006+b*.007]],.95);
        for(let m=0;m<4;m++)stroke([[sign*(r+m*(len-r)/4),y],[sign*(r+(m+.5)*(len-r)/4),y-.042*(1-m/4)]],.9);
      }
      stroke([[0,.83],[.14*sign,.92],[.13*sign,1]]);
      stroke([[sign*.2,1],[sign*.115,1]],2);
    }
    pen.restore();
  }
  function paint(){
    const rect=canvas.getBoundingClientRect();
    if(!rect.width||!rect.height)return;
    w=rect.width;h=rect.height;scale=Math.min(2,devicePixelRatio||1);
    for(const c of [base,canvas]){c.width=w*scale;c.height=h*scale}
    pen.setTransform(scale,0,0,scale,0,0);
    ctx.setTransform(scale,0,0,scale,0,0);
    const mobile=w<770;
    const ah=Math.min(h*.42,w*.25),ground=h*.919;
    const sites=[[-.28,1.32],[.08,.95],[.225,.44],[.33,.25],[.425,.15],[.565,.12],[.69,.23],[.82,.54],[.952,1.06],[1.22,1.32]];
    wires=[];
    sites.forEach(([x,v],i)=>{
      if(i>0&&i<sites.length-1)pylon(w*x,ground,ah*v,.1+.46*v);
      if(!i)return;
      const [px,pv]=sites[i-1];
      for(let k=0;k<3;k++)for(const sign of [-1,1]){
        const offset=[.16,.215,.245][k]*sign;
        const y=[.896,.766,.626][k];
        const xa=w*px+offset*ah*pv,xb=w*x+offset*ah*v,ya=ground-ah*y*pv,yb=ground-ah*y*v;
        const line=t=>[xa+(xb-xa)*t,ya+(yb-ya)*t+4*t*(1-t)*ah*.085*(v+pv)];
        path(Array.from({length:37},(_,ix)=>line(ix/36)),`rgba(166,119,46,${.08+.16*v})`,mobile?.55:.85);
        if(sign===1&&k!==1)wires.push(line);
      }
    });
    const field=pen.createLinearGradient(0,0,w,0);
    for(const [t,a] of [[0,.34],[.24,.15],[.5,.06],[.74,.18],[1,.34]])field.addColorStop(t,`rgba(194,147,66,${a})`);
    for(let i=0;i<39;i++){
      const f=i/38;
      const wave=t=>[w*t,ground-ah*(.32+.25*Math.sin(t*6.8+1.48+f*.94)+.102*Math.cos(t*14-2.8*f)-.2*f)];
      path(Array.from({length:221},(_,ix)=>wave(ix/220)),field,.76);
      if(i%5===0)wires.push(wave);
    }
    for(let i=0;i<1100;i++){
      const v=Math.sin(i*358.623)*17077,u=Math.cos(i*193.17)*48031;
      const x=v-Math.floor(v),y=u-Math.floor(u);
      pen.fillStyle=`rgba(182,138,66,${.06+.29*Math.abs(2*x-1)})`;
      pen.fillRect(x*w,ground-ah*(.9*y*y+.05*Math.cos(x*18)),1.3,1.3);
    }
    const wash=pen.createLinearGradient(0,ground-ah*.1,0,ground+ah*.26);
    wash.addColorStop(0,'#ffffff00');wash.addColorStop(1,'#fff');
    pen.fillStyle=wash;pen.fillRect(0,0,w,h);draw();
  }
  function draw(){
    ctx.clearRect(0,0,w,h);
    ctx.drawImage(base,0,0,w,h);
    for(const [i,line] of wires.entries()){
      const t=(time/(i<18?7700:17400)+i*.389)%1;
      const [x,y]=line(i%2?t:1-t);
      ctx.globalAlpha=.95*Math.sin(t*Math.PI);
      ctx.fillStyle='#b88130';ctx.beginPath();ctx.arc(x,y,1.9,0,Math.PI*2);ctx.fill();
      ctx.fillStyle='#e6bd6945';ctx.beginPath();ctx.arc(x,y,5.4,0,Math.PI*2);ctx.fill();
    }
    ctx.globalAlpha=1;
  }
  function tick(now){
    if(now-last>=32){time+=Math.min(80,now-last);last=now;draw()}
    frame=requestAnimationFrame(tick);
  }
  function update(){
    cancelAnimationFrame(frame);
    toggle.hidden=reduced.matches;
    toggle.ariaPressed=String(paused);
    toggle.title=toggle.ariaLabel=t(paused?'play':'pause');
    if(visible&&!document.hidden&&!paused&&!reduced.matches)frame=requestAnimationFrame(tick);
  }
  toggle.onclick=()=>{paused=!paused;update()};
  document.addEventListener('visibilitychange',update);
  reduced.addEventListener('change',update);
  new ResizeObserver(paint).observe(canvas);
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;update()}).observe(canvas);
})();
