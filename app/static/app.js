(function(){
  const root = document.documentElement;

  function setTheme(t){
    root.dataset.theme = t;
    localStorage.setItem("theme", t);
  }

  const saved = localStorage.getItem("theme");
  if(saved) setTheme(saved);

  const btn = document.getElementById("themeToggle");
  if(btn){
    btn.addEventListener("click", ()=>{
      const next = (root.dataset.theme === "light") ? "dark" : "light";
      setTheme(next);
    });
  }

  // toast із cookie "toast"
  function getCookie(name){
    const m = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return m ? decodeURIComponent(m[2]) : null;
  }
  function deleteCookie(name){
    document.cookie = name + "=; Max-Age=0; path=/; samesite=lax";
  }

const raw = getCookie("toast");
if(raw){
  let msg = raw;
  try{
    // urlsafe base64 -> normal base64 padding
    const padded = raw.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((raw.length + 3) % 4);
    msg = decodeURIComponent(Array.from(atob(padded), c => "%" + c.charCodeAt(0).toString(16).padStart(2,"0")).join(""));
  }catch(e){ /* ignore */ }

  const el = document.getElementById("toast");
  if(el){
    el.textContent = msg;
    el.classList.add("show");
    setTimeout(()=> el.classList.remove("show"), 2600);
    setTimeout(()=> deleteCookie("toast"), 50);
  }
}

})();
