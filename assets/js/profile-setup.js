(() => {
 const $=id=>document.getElementById(id);
 const preview=(input,target)=>$(input)?.addEventListener("change",e=>{
  const file=e.target.files?.[0]; if(!file)return;
  if(!["image/jpeg","image/png","image/webp"].includes(file.type)){alert("Use JPG, PNG ou WebP.");e.target.value="";return;}
  if(file.size>5*1024*1024){alert("A imagem deve ter até 5 MB.");e.target.value="";return;}
  const url=URL.createObjectURL(file),el=$(target);el.style.backgroundImage="url('"+url+"')";el.querySelector("svg")?.remove();
 });
 preview("avatarFile","avatarPreview");preview("bannerFile","bannerPreview");
 $("profileForm")?.addEventListener("submit",e=>{e.preventDefault();const a=$("profileAlert");a.textContent="A personalização visual está pronta. O salvamento do perfil será conectado à API de contas na próxima etapa.";a.classList.add("visible");});
 $("skipProfile")?.addEventListener("click",()=>{location.href="/";});
})();