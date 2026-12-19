const $=id=>document.getElementById(id), app=$('app'),modal=$('modal'),pick=$('pick')
const brand='<div class="brand"><svg viewBox="0 0 40 40"><rect width="40" height="40" rx="12" fill="#365bed"/><path d="M6 30L19 7H22L34 30H27L20 17L13 30Z M17 30L20 24L24 30Z" fill="white"/></svg>Atlas</div>'
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const size=n=>n<1024?n+' Б':n<1048576?(n/1024).toFixed(1)+' КиБ':(n/1048576).toFixed(2)+' МиБ'
const date=t=>new Date(t*1000).toLocaleDateString('ru')
let data,view='Мои файлы',folder='',query='',target='',resume=null,busy=false,timer,previewURL

function notice(t){
  clearTimeout(timer);
  $('notice').hidden=false;
  $('notice').textContent=t;
  timer=setTimeout(()=>$('notice').hidden=true,4500)
}
window.onunhandledrejection=e=>{
  if(modal.open) $('error').textContent=e.reason.message;else notice(e.reason.message)
}

async function api(action,obj={}){
  const r=await fetch('/api/'+action,{method:'POST',body:obj instanceof Blob?obj:JSON.stringify(obj)})
  if(r.status===401){
    login();
    throw Error('Войдите в Atlas')
  }
  if(!r.ok)throw Error(await r.text())
  return r.json()
}

function login(){
  modal.close();
  data=null
  app.innerHTML='<section id="login" class="panel">'+brand+
  '<h1>Ваши файлы</h1><p>Войдите или создайте локальный аккаунт. Первый пользователь управляет кластером.</p><form id="auth"><input required pattern="[a-zA-Z0-9_\\-]{3,32}" id="user" placeholder="Логин латиницей" autocomplete="username"><input id="pass" required minlength="8" type="password" placeholder="Пароль от 8 символов" autocomplete="current-password"><button class="primary" value="login">Войти</button><button value="register">Создать аккаунт</button></form></section>'
  $('auth').onsubmit=async e=>{
    e.preventDefault();
    await api(e.submitter.value,{User:$('user').value,Password:$('pass').value});
    go('Мои файлы')
  }
}

async function go(v,f=''){
  view=v;
  folder=f;
  query='';
  await load()
}

async function load(){
  data=await api('list')
  const tabs=['Мои файлы','Доступные мне','Корзина'];
  if(data.Admin)tabs.push('Кластер')
  app.innerHTML='<aside>'+brand+'<small>Хранилище</small>'+
  tabs.map(t=>'<button data-tab="'+t+'" class="'+(view===t&&!folder?'active':'')+'">'+t+'</button>').join('')+
  '<small>Папки</small>'+
  (data.Folders||[]).map((f,i)=>'<button class="clip '+(folder===f?'active':'')+'" data-dir="'+i+'">▱　'+esc(f)+'</button>').join('')+
  '<button onclick="newFolder()">＋ Папка</button></aside><main><div class="bar"><small>Личный диск　/　'+
  esc(data.User)+
  '</small><button onclick="logout()">Выйти</button></div><div id="body"></div></main>'
  document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>go(b.dataset.tab))
  document.querySelectorAll('[data-dir]').forEach(b=>b.onclick=()=>go('Мои файлы',data.Folders[b.dataset.dir]))
  if(view==='Кластер'){
    await statusPage();
    return
  }
  const own=data.Files.filter(f=>f.Owner===data.User&&!f.Trash)
  let rings=''
  for(let i=0;i<20;i++)rings+='<ellipse cx="'+(100+i*9)+'" cy="106" rx="92" ry="73" transform="rotate('+i*5+' '+(100+i*9)+' 106)"/>'
  $('body').innerHTML='<div class="bar"><h1 class="clip">'+esc(folder||view)+'</h1>'+(
  view==='Мои файлы'?'<button class="primary" onclick="choose()">↑　Загрузить</button>':'')+
  '</div>'+
  (
  view==='Мои файлы'&&!folder?'<section class="hero"><svg viewBox="0 0 380 210" fill="none" stroke="#bce7ff">'+rings+
  '</svg><div><small>Объём текущих версий</small><strong>'+
  size(own.reduce((n,f)=>n+f.Versions.at(-1).Size,0))+
  '</strong>'+
  own.length+
  ' файлов　·　2 копии при записи</div></section>':'')+
  '<div id="progress"></div>'+
  data.Jobs.map((j,i)=>'<p class="line">'+esc(j.Name)+' · '+j.Blocks.length+' блоков <button onclick="choose(null,'+i+
  ')">Продолжить</button><button onclick="cancelJob('+
  i+
  ')">Отменить</button></p>').join('')+
  '<div class="bar"><input id="search" placeholder="Поиск по названию" value="'+
  esc(query)+
  '"><small>По дате обновления ↓</small></div><section class="panel list" id="files"></section>'
  $('search').oninput=e=>{
    query=e.target.value;
    rows()
  };
  rows()
}

function rows(){
  const files=data.Files.filter(f=>(view==='Корзина'?f.Trash:view==='Доступные мне'?f.Owner!==data.User:!f.Trash&&f.Owner===data.User&&(!folder||folder===f.Folder))&&f.Name.toLowerCase().includes(query.toLowerCase())).sort((a,b)=>b.Versions.at(-1).Time-a.Versions.at(-1).Time)
  $('files').innerHTML=files.map(f=>{
    const v=f.Versions.at(-1)
    return '<div class="row" data-id="'+f.ID+'"><span class="tile">'+esc(f.Name.split('.').at(-1).slice(0,4).toUpperCase())+'</span><div><b>'+
    esc(f.Name)+
    '</b><small>'+
    esc(f.Owner===data.User?(f.Folder||'Мой диск'):f.Owner)+
    ' · '+
    size(v.Size)+
    '</small></div><small>'+
    v.Blocks.length+
    ' бл.</small><small>'+
    date(v.Time)+
    '</small><button aria-label="Действия">•••</button></div>'
  }).join('')||'<div class="empty"><h2>'+(query?'Совпадений нет':'Здесь пока пусто')+'</h2><p>'+(
  view==='Мои файлы'&&!query?'Перетащите файлы сюда или нажмите «Загрузить»':'')+
  '</p></div>'
  document.querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>details(b.dataset.id))
}

async function logout(){
  await api('logout');
  login()
}

async function newFolder(){
  const Name=prompt('Название папки');
  if(Name){
    await api('folder',{Name});
    go('Мои файлы',Name)
  }
}

async function cancelJob(i){
  await api('cancel',{ID:data.Jobs[i].ID});
  load()
}

function choose(id='',i){
  if(busy)return;
  modal.close();
  resume=data.Jobs[i];
  target=id||'';
  pick.multiple=!id&&!resume;
  pick.value='';
  pick.click()
}
pick.onchange=()=>send([...pick.files],target,resume)
window.ondragover=e=>e.preventDefault()
window.ondrop=e=>{
  e.preventDefault();
  if(data&&view==='Мои файлы'&&!modal.open)send([...e.dataTransfer.files])
}

async function send(files,id='',job){
  if(busy)return;
  busy=true
  try{
    for(const f of files){
      const j=job||await api('begin',{Name:f.name,Size:f.size,Folder:folder,ID:id})
      if(j.Size!==f.size||j.Name!==f.name)throw Error('Выберите исходный файл')
      for(let i=0;i*1048576<f.size;i++){
        const b=f.slice(i*1048576,(i+1)*1048576)
        if($('progress'))$('progress').innerHTML='<p>'+esc(f.name)+' · блок '+(i+1)+' из '+Math.ceil(f.size/1048576)+'</p><progress value="'+i+'" max="'+Math.ceil(f.size/1048576)+
        '"></progress>'
        if(i<j.Blocks.length){
          const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await b.arrayBuffer())),n=>n.toString(16).padStart(2,'0')).join('')
          if(hash!==j.Blocks[i])throw Error('Содержимое файла изменилось')
        }else await api('block?id='+j.ID+'&i='+i,b)
      }
      await api('finish',{ID:j.ID});
      notice('Загружено · '+f.name)
    }
  }finally{
    busy=false;
    if(data)await load()
  }
}
let current
modal.onclose=()=>{
  if(previewURL)URL.revokeObjectURL(previewURL)
}

function details(id){
  const f=current=data.Files.find(x=>x.ID===id),url='/download/'+id
  const owner=f.Owner===data.User
  modal.innerHTML='<div class="bar"><small>'+size(f.Versions.at(-1).Size)+'</small><button onclick="modal.close()">Закрыть</button></div><h2>'+
  esc(f.Name)+
  '</h2><div id="error"></div>'+
  (
  f.Trash?'<button id="trash">Восстановить</button>':'<div id="preview"></div><div class="line"><a href="'+url+'">Скачать ↓</a>'+(
  owner?'<button id="version">Новая версия</button><button id="rename">Переименовать</button></div><hr><div class="line"><select id="move"><option value="">Мой диск</option>'+
  (data.Folders||[]).map(d=>'<option>'+esc(d)+'</option>').join('')+
  '</select><button id="trash">В корзину</button></div><h2>Доступ на чтение</h2><div class="line"><input id="reader" placeholder="Логин" value="'+
  esc(f.Reader)+
  '"><button id="share">Сохранить</button></div><p>Очистите поле, чтобы отозвать доступ.</p><button id="link">'+(
  f.Link?'Отозвать ссылку':'Создать публичную ссылку')+
  '</button>'+(
  f.Link?'<p><input readonly onclick="this.select()" value="'+location.origin+url+'?key='+f.Link+'"></p>':'')+
  '<hr><button id="inspect">Карта блоков</button><div id="map"></div><hr><h2>История версий</h2>'+
  f.Versions.map((v,i)=>'<p class="line"><a href="'+url+'?v='+i+'">v'+(i+1)+' · '+date(v.Time)+' · '+size(v.Size)+'</a>'+(
  i<f.Versions.length-1?'<button onclick="changeFile(\'restore\',{Index:'+i+'})">Вернуть</button>':'')+
  '</p>').reverse().join(''):'</div>'))
  modal.showModal()
  if($('trash'))$('trash').onclick=()=>changeFile('trash')
  if(f.Trash)return
  if(owner){
    $('inspect').onclick=async()=>{
      const box=$('map')
      box.textContent='Проверяем копии…'
      const rows=await api('inspect',{ID:id})
      box.innerHTML='<p>Первые 16 блоков · SHA-256 и узлы 1, 2, 3</p>'+
      rows.map((row,i)=>
      '<div class="bar"><code>'+(i+1)+' · '+row.Hash.slice(0,12)+'</code><div>'+
      row.Copies.map((ok,k)=>'<span class="'+(ok?'online':'')+'">'+(ok?'●':'○')+' '+(k+1)+'</span>').join('　')+
      '</div></div>').join('')+
      '<small>● копия проверена　○ нет доступной копии</small>'
    }
    $('version').onclick=()=>choose(id)
    $('rename').onclick=()=>{
      const Name=prompt('Имя файла',f.Name);
      if(Name)changeFile('rename',{Name})
    }
    $('move').value=f.Folder;
    $('move').onchange=e=>changeFile('move',{Folder:e.target.value})
    $('share').onclick=()=>changeFile('share',{Reader:$('reader').value})
    $('link').onclick=()=>changeFile('link')
  }
  const ext=f.Name.split('.').at(-1).toLowerCase()
  if(f.Versions.at(-1).Size<=20*1048576&&['png','jpg','jpeg','webp','gif','txt','md','mp4'].includes(ext))preview(url,ext,$('preview'))
}

async function preview(url,ext,box){
  const r=await fetch(url);
  if(!r.ok)return
  const b=await r.blob();
  if(!modal.open||!box.isConnected)return
  if(ext==='txt'||ext==='md'){
    let el=document.createElement('pre');
    el.textContent=await b.slice(0,4096).text();
    box.append(el);
    return
  }
  let el=document.createElement(ext==='mp4'?'video':'img');
  el.controls=true;
  el.src=previewURL=URL.createObjectURL(b);
  box.append(el)
}

async function changeFile(op,q={}){
  const ID=current.ID;
  await api(op,{ID,...q});
  modal.close();
  await load();
  if(op==='link')details(ID)
}

async function statusPage(op='status',Index=0){
  const d=await api(op,{Index});
  if(view!=='Кластер'||!data)return
  $('body').innerHTML='<div class="bar"><h1>Кластер</h1><button onclick="statusPage()">Обновить</button></div><div class="cards">'+
  d.nodes.map((n,i)=>'<section class="panel"><small>NODE 0'+(i+1)+'</small><strong class="'+n+'">● '+n+'</strong><button onclick="statusPage(\'pause\','+i+
  ')">'+(
  n==='paused'?'Подключить':'Изолировать')+
  '</button></section>').join('')+
  '</div><div class="cards">'+
  [['Уникальные блоки',d.blocks],['Все версии',size(d.bytes)],['Копии восстановлены',d.repairs]].map(([k,v])=>'<section class="panel"><small>'+k+'</small><strong>'+v+'</strong></section>').join('')+
  '</div><section class="panel"><h2>Контроль целостности</h2><p>'+
  esc(d.last||'Проверка запускается каждые 30 секунд')+
  '</p><p>Неудачных чтений и неполных записей блоков с запуска · '+
  d.errors+
  '</p><button class="primary" onclick="statusPage(\'repair\')">Проверить и восстановить</button><p>Изоляция блокирует обращения шлюза к узлу. Для записи нужны два узла, для чтения — хотя бы одна исправная копия каждого блока.</p></section>'
}
load().catch(e=>{
  if(data)notice(e.message);else login()
})
