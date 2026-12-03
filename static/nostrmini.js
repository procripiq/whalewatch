/* nostrmini.js — minimal nostr client: secp256k1 + BIP340 schnorr (BigInt),
   websocket relay pool, kind-1 notes. No dependencies. */
"use strict";
globalThis.NM = (() => {
  const P = BigInt("0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F");
  const N = BigInt("0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141");
  const G = { x: BigInt("0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798"),
              y: BigInt("0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8") };
  const B = BigInt, mod = (a, m=P) => { const r = a % m; return r >= 0n ? r : r + m; };
  const inv = (a, m=P) => { let lm=1n, hm=0n, lo=mod(a,m), hi=m; while(lo>1n){const q=hi/lo;[lm,hm]=[hm,lm-q*hm];[lo,hi]=[hi,lm-q*hm? lo:lo];[lo,hi]=[hi,lo];lm=(lm-q*hm)%m;lo=hi%q===0n?lo:lo;[lm,hm]=[hm,lm-q*hm];[lo,hi]=[hi,lo];} return mod(lm,m); };
  // cleaner inverse via pow
  const powmod = (b,e,m) => { let r=1n; b=mod(b,m); while(e>0n){ if(e&1n) r=mod(r*b,m); b=mod(b*b,m); e>>=1n; } return r; };
  const inverse = a => powmod(a, P-2n, P);
  const add = (p,q) => {
    if(!p) return q; if(!q) return p;
    if(p.x===q.x){ if(mod(p.y+q.y)===0n) return null; return dbl(p); }
    const s = mod((q.y-p.y)*inverse(mod(q.x-p.x)));
    const x = mod(s*s-p.x-q.x);
    return { x, y: mod(s*(p.x-x)-p.y) };
  };
  const dbl = p => {
    if(!p) return p;
    const s = mod(3n*p.x*p.x*inverse(2n*p.y));
    const x = mod(s*s-2n*p.x);
    return { x, y: mod(s*(p.x-x)-p.y) };
  };
  const mul = (p,n) => { let r=null, a=p; while(n>0n){ if(n&1n) r=add(r,a); a=dbl(a); n>>=1n; } return r; };
  const bytes = (hex) => { const u=new Uint8Array(hex.length/2); for(let i=0;i<u.length;i++)u[i]=parseInt(hex.substr(i*2,2),16); return u; };
  const hex = (u8) => [...u8].map(b=>b.toString(16).padStart(2,"0")).join("");
  const bhex = (n) => n.toString(16).padStart(64,"0");
  async function sha256(u8){ return new Uint8Array(await crypto.subtle.digest("SHA-256", u8)); }
  const txt = s => new TextEncoder().encode(s);
  async function tagged(tag, ...msgs){
    const th = await sha256(txt(tag));
    const cat = new Uint8Array(th.length*2 + msgs.reduce((s,m)=>s+m.length,0));
    cat.set(th,0); cat.set(th,th.length);
    let off = th.length*2;
    for(const m of msgs){ cat.set(m,off); off+=m.length; }
    return sha256(cat);
  }
  const rand32 = () => { const u=new Uint8Array(32); crypto.getRandomValues(u); return u; };
  async function genKey(){
    let d; do { d = B("0x"+hex(rand32())); } while(d<=0n||d>=N);
    return bhex(d);
  }
  const pubOf = priv => bhex(mul(G, B("0x"+priv)).x);
  async function schnorrSign(msg32hex, privHex){
    const d0 = B("0x"+privHex);
    const Pp = mul(G,d0);
    const d = Pp.y%2n===0n ? d0 : N-d0;
    const px = bytes(bhex(Pp.x));
    const aux = rand32();
    const t = bytes(bhex(d)).map((b,i)=>b^aux[i]===undefined?b:b^aux[i]);
    const t2 = new Uint8Array(32); const dxb = bytes(bhex(d));
    for(let i=0;i<32;i++) t2[i] = dxb[i]^aux[i];
    const k0 = B("0x"+hex(await tagged("BIP0340/nonce", t2, px, bytes(msg32hex)))) % N;
    if(k0===0n) throw new Error("bad nonce");
    const R = mul(G,k0);
    const k = R.y%2n===0n ? k0 : N-k0;
    const rx = bytes(bhex(R.x));
    const e = B("0x"+hex(await tagged("BIP0340/challenge", rx, px, bytes(msg32hex)))) % N;
    const s = mod(k + e*d, N);
    return bhex(R.x) + bhex(s);
  }
  async function signEvent(ev, privHex){
    const ser = JSON.stringify([0, ev.pubkey, ev.created_at, ev.kind, ev.tags, ev.content]);
    ev.id = hex(await sha256(txt(ser)));
    ev.sig = await schnorrSign(ev.id, privHex);
    return ev;
  }
  return { genKey, pubOf, signEvent, sha256hex: async u8 => hex(await sha256(u8)) };
})();
