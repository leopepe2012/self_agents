/** Shared verification for externally signed retirement statements; no private key handling. */
import crypto from 'node:crypto';
import { pathToFileURL } from 'node:url';
import fs from 'node:fs';
export function verifyRetirement(key,envelope) {
  const decode=(v,n)=> {
    if(typeof v!=='string'||v.length>4*1024*1024) throw Error('invalid signature encoding');
    const b=Buffer.from(v,'base64');
    if(b.toString('base64')!==v || (n!==undefined&&b.length!==n)) throw Error('invalid signature encoding');
    return b;
  };
  const pk=crypto.createPublicKey({key:decode(key,44),format:'der',type:'spki'});
  if(pk.asymmetricKeyType!=='ed25519') throw Error('expected Ed25519 public key');
  if(envelope===null) return null;
  if(Object.keys(envelope).sort().join(',')!=='signature,statement') throw Error('invalid signed envelope');
  const raw=decode(envelope.statement),sig=decode(envelope.signature,64);
  if(!crypto.verify(null,raw,pk,sig)) throw Error('retirement signature invalid');
  return JSON.parse(raw.toString('utf8'));
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  try {
    const v=JSON.parse(fs.readFileSync(0,'utf8'));
    process.stdout.write(JSON.stringify(verifyRetirement(v.key,v.envelope)));
  } catch(e) { process.stderr.write(e.message);process.exitCode=1; }
}
