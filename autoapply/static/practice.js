/* Interview practice (2026-12-13): runs a session rendered by _practice_panel.html, on /practice and in the Coach
   drawer's Practice tab (ask.js calls jspPractice.mount after it inserts the panel). Nothing is recorded: no microphone,
   speech or recording API. The self-check is never sent. */
(function(){"use strict";
function mount(box){if(!box||box.dataset.mounted)return;box.dataset.mounted="1";
 const steps=[...box.querySelectorAll(".pr-step")],done=box.querySelector(".pr-done"),t0=Date.now();let i=0,tick=0;
 const fd=o=>{const f=new FormData();for(const k in o)f.append(k,o[k]);return f};
 const show=(s,on)=>s.forEach(n=>n.hidden=!on);
 steps.forEach(st=>{
  const say=st.querySelector(".pr-say"),typ=st.querySelector(".pr-type"),after=[...st.querySelectorAll(".pr-check,.pr-keep,.pr-next")];
  st.querySelectorAll("[data-mode]").forEach(b=>b.onclick=()=>{const isSay=b.dataset.mode==="say";
   say.hidden=!isSay;typ.hidden=isSay;st.querySelector("[data-note-wrap]").hidden=!isSay;show(after,true);
   st.querySelectorAll("[data-mode]").forEach(x=>{x.classList.remove("primary");x.setAttribute("aria-pressed",String(x===b))});
   if(!isSay)st.querySelector("[data-answer]").focus()});
  const clock=st.querySelector("[data-clock]"),tb=st.querySelector("[data-timer]");let left=120,running=false;
  const draw=()=>{const m=Math.floor(Math.abs(left)/60),s=String(Math.abs(left)%60).padStart(2,"0");clock.textContent=(left<0?"+":"")+m+":"+s};
  tb.onclick=()=>{running=!running;tb.textContent=running?"Stop":"Start again";clearInterval(tick);
   if(running){left=120;draw();tick=setInterval(()=>{left--;draw()},1000)}};
  st.querySelector("[data-keep]").onclick=async e=>{const typed=st.querySelector("[data-answer]").value.trim(),note=st.querySelector("[data-note]").value.trim();
   const answer=typ.hidden?note:typed;if(!answer){(typ.hidden?st.querySelector("[data-note]"):st.querySelector("[data-answer]")).focus();return}
   const r=await fetch("/practice/story",{method:"POST",body:fd({question:st.dataset.question,answer,skill:st.dataset.skill}),credentials:"same-origin"});
   if(r.ok){e.target.hidden=true;st.querySelector("[data-kept]").hidden=false}};
  const fbb=st.querySelector("[data-feedback]"),fbo=st.querySelector("[data-fb]");
  if(fbb)fbb.onclick=async()=>{const answer=st.querySelector("[data-answer]").value.trim();if(!answer){st.querySelector("[data-answer]").focus();return}
   fbb.disabled=true;fbb.textContent="Reading your answer…";fbo.hidden=false;fbo.textContent="";
   let j={};try{const r=await fetch("/practice/feedback",{method:"POST",body:fd({question:st.dataset.question,answer}),credentials:"same-origin"});j=await r.json()}catch(_){}
   fbb.disabled=false;fbb.textContent="Get feedback again";
   if(j.kind==="reply"){fbo.textContent=j.text;const by=document.createElement("span");by.className="by";by.textContent="Written by "+j.model+" on your account";fbo.append(by)}
   else if(j.kind==="crisis"){fbo.innerHTML=j.html||""}
   else fbo.textContent={off:"Feedback needs Chat with your coach, in Settings under Daily run.",no_source:"No AI source is on. Turn one on in Settings, under Daily run.",budget:"This month's AI budget is used up."}[j.kind]||"Your AI didn't answer. Try again in a moment."};
  st.querySelector("[data-next]").onclick=async()=>{clearInterval(tick);st.hidden=true;i++;
   if(i<steps.length){steps[i].hidden=false;steps[i].querySelector(".pr-q").focus?.();return}
   const minutes=Math.max(1,Math.min(60,Math.round((Date.now()-t0)/60000)));
   try{const r=await fetch("/practice/done",{method:"POST",body:fd({question_ids:box.dataset.ids,minutes}),credentials:"same-origin"});
    const j=await r.json();done.querySelector("[data-minutes]").textContent=j.minutes?`${j.minutes} minute${j.minutes===1?"":"s"} added to interview prep on your plan for today.`:""}catch(_){}
   done.hidden=false};
 })}
window.jspPractice={mount};
const all=()=>document.querySelectorAll("[data-practice]").forEach(mount);
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",all);else all();})();
