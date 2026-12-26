// Six original 32 × 32 portraits. All drawing is on an integer grid, with no font or image dependencies.
var animal = (() => {
  const ink = '#1c202b', milk = '#fffdf1', pink = '#fc8896';
  const draw = (id) => {
    const px = Array.from({length:32}, () => Array(32).fill(''));
    const rect = (c,x,y,w=1,h=1) => {
      for (let j=y; j<y+h; j++) px[j].fill(c,x,x+w);
    };
    // Draw a shape from [first column, last column, number of scanlines] runs.
    const rows = (c,y,...runs) => {
      for(const [l,r,n=1] of runs){rect(c,l,y,r-l+1,n); y+=n;}
    };
    const both = (c,x,y,w=1,h=1) => {
      rect(c,x,y,w,h); rect(c,32-x-w,y,w,h);
    };
    const cheeks = y => both(pink,6,y,4,2);
    const eyes = (x,y,w=3,h=4) => {
      both(ink,x,y,w,h);
      rect('#ffffff',x+1,y+1); rect('#ffffff',33-x-w,y+1);
    };
    // Cover the outside edge only. Interior detail can be just one pixel thick.
    const outline = () => {
      const mask=px.map(line=>line.slice());
      for(let y=0;y<32;y++)for(let x=0;x<32;x++)if(!mask[y][x]){
        const side = [-2,-1,1,2].some(d => mask[y+d]?.[x] || mask[y][x+d]);
        if(side||mask[y+1]?.[x-1]||mask[y+1]?.[x+1]||mask[y-1]?.[x-1]||mask[y-1]?.[x+1]) px[y][x]=ink;
      }
    };
    if(id===0){ // 水豚 — a very relaxed bather with a tangerine
      const tan='#d99556', light='#f8b86d', shadow='#a65a3c', muzzle='#854632';
      rows(shadow,9,[13,23,2],[11,26,2],[9,27,2],[5,28,2],[3,28,7],[4,27,2],[7,25,2],[12,22]);
      rows(tan,9,[13,22,2],[11,25,2],[9,26,2],[5,26,2],[3,26,5],[4,25,2],[7,23,2]);
      rows(light,10,[13,20],[11,15],[10,12],[9,10,2],[5,8]);
      rows(ink,8,[23,26],[22,27,4],[23,26]);
      rect(shadow,23,9,4,3);rect(light,23,9,3);rect(muzzle,24,11,2,2);
      rows(shadow,16,[4,8],[3,10,2],[3,11,5],[4,10,2],[7,9]);
      rows(muzzle,17,[3,8],[3,9,5],[4,8,2]);
      rect(ink,3,17,4,2); rect(ink,3,19,2);rect(ink,3,22,5);
      rect(ink,7,21);rect(ink,13,16,6,2);rect(ink,12,15);rect('#f78067',16,19,5,2);
      // Mandarin, stem and leaf
      rows(ink,4,[11,18],[10,19,5],[11,18],[13,16]);
      rect('#f47820',11,5,8,4);rect('#ffa722',12,5,6,5);rect('#fff187',12,6,2);
      rect(ink,14,2,2,3);rect('#63bf71',16,2,4,2);rect('#389a60',16,3,2);
    }
    if(id===1){ // 海豹 — headphones and little whiskers
      const ice='#d7edfb', sky='#90b7de', blue='#356acf', bright='#68dbff';
      rows(ink,4,[11,20],[8,23],[6,25,2],[5,26,2],[4,27,10]);
      rows(blue,5,[11,20],[8,23],[7,24,2],[6,25,2],[5,26,6]);
      rect(bright,11,5,8);both(bright,8,6,3);
      rows(sky,8,[12,19],[9,22],[8,23,2],[7,24,2],[5,26,3],[4,27,8],[6,25,2],[9,22],[12,19]);
      rows(ice,8,[12,19],[9,22],[8,23,2],[7,24,2],[5,26,3],[4,26,7],[7,24,2],[10,21]);
      rows('#fffefa',9,[11,19],[9,21,2],[8,22,2],[7,23,2],[5,24,6],[6,24,3],[10,21]);
      both(ink,2,14,5,9);both(ink,3,13,4,11);
      both(blue,3,15,3,7);both(bright,4,14,2,7);both(milk,4,15,1,3);
      eyes(9,16);both(pink,8,20,4,2);
      rect(ink,14,19,4,2);rect(ink,15,21,2);both(ink,13,22,2);both(ink,12,21);
      both(ink,4,22,5);both(ink,3,25,3);both(ink,6,24,3);
      both(sky,11,23);both(sky,10,22);
    }
    if(id===2){ // 企鹅 — an optimistic polar explorer
      const navy='#303957', denim='#536382', cream='#fff3da';
      rows(navy,3,[13,18],[10,21],[8,23],[7,24],[6,25,2],[5,26,3],[4,27,4],[3,28,9],[6,25,2]);
      rect(denim,12,4,7);rect(denim,9,5,4);rect(denim,8,6,2);rect(denim,7,7,2);
      both('#eeb893',9,10,4);both('#eeb893',7,11,7);both('#eeb893',6,12,9,2);
      rows('#eeb893',14,[6,25,4],[5,26,5],[7,24,2]);
      both(cream,9,10,4);both(cream,7,11,7);both(cream,6,12,9,2);
      rows(cream,14,[6,24,4],[5,25,4],[8,23,2]);
      eyes(9,15);cheeks(19);
      rows(ink,17,[14,17],[13,18,3],[14,17],[15,16]);
      rect('#ffb421',14,18,4,2);rect('#ffda46',14,18,3);rect('#ef7324',15,20,2);
      rows(ink,22,[5,8],[4,12],[4,26,3],[6,24],[8,22]);
      rows('#d6384c',23,[5,8],[5,25,2],[6,24],[8,22]);
      rect('#ff7157',6,24,7);rect('#ff7157',9,25,11);
      rect(ink,20,26,6,4);rect('#e53f42',21,26,4,4);rect('#ff8258',22,26,2,2);
    }
    if(id===3){ // 狐狸 — trying hard to keep a straight face
      const orange='#fc8732', deep='#c94e27', pale='#ffb848', cream='#fff1ce';
      both(ink,4,4,2);both(ink,4,5,4);both(ink,4,6,6);both(ink,4,7,7,3);
      both(deep,4,8,8,8);both(orange,4,7,3,5);both(orange,7,8,2,3);
      both('#803943',6,9,2,5);both('#803943',8,10,2,4);both('#fc8584',7,11,2,3);
      rows(deep,9,[11,20],[10,21],[9,22],[8,23],[7,24],[6,25],[5,26],[3,28],[4,27,2],[2,29],[3,28],[5,26],[7,24],[9,22],[11,20],[13,18]);
      rows(orange,9,[11,20],[10,21],[9,22],[8,23],[7,24],[6,25],[5,26],[3,28],[4,27,2],[2,29],[6,25],[9,22],[12,19]);
      rect(pale,11,9,8);rect(pale,9,11,3);rect(pale,10,10,3);
      both('#f7c694',3,20,5);both('#f7c694',3,21,8);rows('#f7c694',22,[5,26],[7,24],[9,22],[11,20],[13,18]);
      both(cream,4,19,4);both(cream,3,20,8);both(cream,4,21,9);rows(cream,22,[6,25],[8,23],[10,21],[13,18]);
      both(ink,8,16,2);both(ink,9,17,4,2);both(ink,11,15,2);
      both('#fa7381',7,20,3);rect(ink,14,21,4,2);rect(ink,15,23,2);rect(ink,16,24,3);
    }
    if(id===4){ // 黑猫 — bright eyes, a gold star and one snaggletooth
      const fur='#474561', coal='#322e48', sheen='#666486', gold='#ffd44d';
      both(coal,4,4,2);both(coal,4,5,4);both(coal,4,6,6);both(coal,4,7,7);both(coal,4,8,9,9);
      both(fur,4,5,2,5);both(fur,6,6,2,4);both(fur,8,7,2,3);both('#ef879f',6,8,2,6);both('#ef879f',8,10,2,4);
      rows(coal,10,[11,20],[9,22],[8,23],[7,24],[5,26],[4,27],[3,28,7],[4,27,2],[6,25],[9,22],[12,19]);
      rows(fur,10,[11,20],[9,22],[8,23],[7,24],[5,26],[4,26],[3,26,7],[6,24,2],[10,21]);
      rect(sheen,11,10,7);rect(sheen,9,11,4);rect(sheen,8,12,2);
      both(ink,7,16,7,4);both(ink,8,15,5,6);both(gold,8,16,5,4);both(ink,10,16,2,4);both(milk,9,16);
      both('#eb7b94',7,21,4);both(ink,2,21,4);both(ink,2,24,3);both(ink,5,23,2);
      rect('#ff9da4',15,20,2);rect(ink,15,21,2);both(ink,13,22,2);both(ink,12,21);
      rect(milk,17,23,2);rect(milk,17,24);
      rect(ink,21,6,3,9);rect(ink,18,9,9,3);rect(ink,20,8,5,5);
      rect(gold,22,7,1,7);rect(gold,19,10,7);rect(gold,21,9,3,3);rect(milk,22,10);
    }
    if(id===5){ // 兔子 — a fresh flower behind one ear
      const ivory='#fff8ee', petal='#fc849f', shadow='#e6afab', light='#ffced1';
      rows(shadow,2,[8,10],[7,11],[6,12,11],[7,12,3]);
      rows(ivory,2,[8,10],[7,11],[6,11,11],[7,12,3]);
      rect(petal,8,5,3,9);rect(light,8,6,1,7);
      rows(shadow,3,[23,25],[21,26],[20,27,3],[19,27,2],[19,26,2],[18,25,4]);
      rows(ivory,3,[23,25],[21,26],[20,26,3],[19,26,2],[19,25,2],[18,24,4]);
      rect(petal,22,6,3,4);rect(petal,21,8,3,6);rect(light,22,6,1,4);
      rows(shadow,12,[10,21],[8,23],[7,24],[6,25,2],[5,26,2],[4,27,7],[6,25,2],[9,22]);
      rows(ivory,12,[10,21],[8,23],[7,24],[6,25,2],[5,26,2],[4,26,6],[6,24],[9,22]);
      eyes(9,19);both(ink,8,18);both(ink,9,19,2);both('#ffa2af',7,23,4,2);
      rect('#cd6272',15,22,2);both(ink,14,23);both(ink,15,24);
      rect(ink,22,9,4,10);rect(ink,19,12,10,4);rect(ink,20,10,8,8);
      rect('#ea5684',22,10,4,8);rect('#ea5684',20,12,8,4);rect(petal,23,10,2,7);rect(petal,20,13,7,2);
      rect('#ffd248',22,12,4,4);rect(milk,23,12,2);
    }
    outline();
    const paths = new Map();
    px.forEach((row,y)=>{
      for(let x=0;x<row.length;){
        const color=row[x], start=x;
        while(x<row.length&&row[x]===color) x++;
        if(color) paths.set(color,(paths.get(color)||'')+'M'+start+' '+y+'H'+x+'v1H'+start+'Z');
      }
    });
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" role="presentation" aria-hidden="true" shape-rendering="crispEdges">'+Array.from(paths,([color,d])=>'<path fill="'+color+'" d="'+d+'"/>').join('')+'</svg>';
  };
  const portraits=Array.from({length:6},(_,i)=>draw(i));
  return i=>portraits[i]||portraits[0];
})();
