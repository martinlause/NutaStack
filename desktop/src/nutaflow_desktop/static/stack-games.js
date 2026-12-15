document.addEventListener('DOMContentLoaded',()=>{
  const t=(de,en)=>window.suiteText(de,en);
  const dialog=document.createElement('dialog');dialog.id='gameModal';dialog.className='stack-extras-dialog';dialog.setAttribute('aria-labelledby','stack-games-title');
  dialog.innerHTML='<div id="gameBox"><div class="stack-dialog-heading"><h2 id="stack-games-title">Minigames</h2><button type="button" class="button secondary" id="gameClose"></button></div><div id="gameMount"></div></div>';
  document.body.append(dialog);
  let cleanup=null;
  const mount=document.getElementById('gameMount');
  function stop(){if(cleanup){cleanup();cleanup=null}mount.replaceChildren()}
  function score(game){try{return parseInt(localStorage.getItem('nutaflow_'+game+'_highscore')||'0',10)||0}catch{return 0}}
  function picker(){
    stop();mount.innerHTML='<div class="game-picker">'+Object.keys(StackGames).map(game=>'<button type="button" class="game-card" data-game="'+game+'"><strong>'+({tetris:'Tetris','2048':'2048',snake:'Snake',dino:'Dino'})[game]+'</strong><span>Highscore '+score(game)+'</span></button>').join('')+'</div>';
    mount.querySelectorAll('[data-game]').forEach(button=>button.onclick=()=>launch(button.dataset.game));
  }
  function launch(game){
    if(!Object.hasOwn(StackGames,game))return;
    stop();mount.innerHTML='<button type="button" class="button secondary" id="gameBack">'+t('Andere Spiele','Other games')+'</button><div id="gameArea"></div>';
    document.getElementById('gameBack').onclick=picker;
    cleanup=StackGames[game](document.getElementById('gameArea'));
  }
  const texts={
    '←→ bewegen · ↑ drehen · ↓ fallen · SPACE Hard Drop':'←→ move · ↑ rotate · ↓ soft drop · SPACE hard drop',
    '← → bewegen · ↑ drehen · ↓ fallen · SPACE Hard Drop':'← → move · ↑ rotate · ↓ soft drop · SPACE hard drop',
    '← → ↑ ↓ steuern':'← → ↑ ↓ move',
    'Leertaste/↑ springen · ↓ ducken · A Auto-Modus':'Space/↑ jump · ↓ duck · A auto mode',
    'Leertaste / ↑ springen · ↓ ducken · über die HCI-Stacks springen, unter den Alerts durchducken':'Space / ↑ jump · ↓ duck · jump over HCI stacks and duck under alerts',
    'Taste A oder Knopf: Auto-Modus zum Zuschauen — zählt nicht für den Highscore':'Press A or use the button for auto mode — does not count towards your high score',
    '🤖 Auto-Modus: an':'Auto mode: on','🤖 Auto-Modus: aus':'Auto mode: off','Nochmal':'Play again'
  };
  const originals=new WeakMap();
  function localize(){
    for(const element of mount.querySelectorAll('.hint,button,.minigame-hud span'))for(const node of element.childNodes){
      if(node.nodeType!==3)continue;
      const previous=originals.get(node);
      const source=previous?.display===node.data?previous.source:node.data;
      const display=texts[source]?t(source,texts[source]):source;
      originals.set(node,{source,display});
      if(node.data!==display)node.data=display;
    }
    const back=document.getElementById('gameBack');if(back){const value=t('Andere Spiele','Other games');if(back.textContent!==value)back.textContent=value;}
  }
  new MutationObserver(localize).observe(mount,{childList:true,subtree:true,characterData:true});
  window.addEventListener('nutastack-language-change',localize);
  function open(){if(location.hash==='#minigames'&&!dialog.open){picker();dialog.showModal()}}
  window.addEventListener('hashchange',open);open();
  function localizeDialog(){
    document.getElementById('gameClose').textContent=t('Schließen','Close');
    document.getElementById('stack-games-title').textContent=t('Minispiele','Minigames');
  }
  localizeDialog();
  document.getElementById('gameClose').onclick=()=>dialog.close();
  dialog.addEventListener('click',event=>{if(event.target===dialog)dialog.close()});
  dialog.addEventListener('close',()=>{stop();if(location.hash==='#minigames')history.replaceState(null,'',location.pathname+location.search)});
  window.addEventListener('pagehide',stop);
  window.addEventListener('nutastack-language-change',localizeDialog);
});
