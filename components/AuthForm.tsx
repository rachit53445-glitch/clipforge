"use client";
import {useState} from "react";
import {useRouter} from "next/navigation";
import {createClient} from "@/lib/supabase/client";
import Brand from "./Brand";
export default function AuthForm({mode}:{mode:"login"|"signup"}) {
 const [email,setEmail]=useState(""); const [password,setPassword]=useState(""); const [busy,setBusy]=useState(false); const [message,setMessage]=useState("");
 const router=useRouter();
 async function submit(e:React.FormEvent){e.preventDefault();setBusy(true);setMessage("");try{
  const supabase=createClient();
  const result=mode==="signup"?await supabase.auth.signUp({email,password}):await supabase.auth.signInWithPassword({email,password});
  if(result.error)throw result.error;
  if(mode==="signup"&&!result.data.session){setMessage("Check your email for the confirmation link, then log in.");}
  else {router.push("/dashboard");router.refresh();}
 }catch(err){setMessage(err instanceof Error?err.message:"Something went wrong.");}finally{setBusy(false);}}
 return <main className="shell"><header className="topbar"><Brand/><a className="muted" href="/">Back to website</a></header><div className="auth-wrap"><section className="surface auth-card"><div className="eyebrow">{mode==="signup"?"Create your account":"Welcome back"}</div><h1>{mode==="signup"?"Start creating with ClipForge":"Log in to ClipForge"}</h1><p className="muted">Your creator workspace, in one place.</p><form onSubmit={submit}><div className="field"><label htmlFor="email">Email</label><input id="email" type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)}/></div><div className="field"><label htmlFor="password">Password</label><input id="password" type="password" minLength={8} autoComplete={mode==="signup"?"new-password":"current-password"} required value={password} onChange={e=>setPassword(e.target.value)}/></div><button className="btn" style={{width:"100%"}} disabled={busy}>{busy?"Please wait…":mode==="signup"?"Create account":"Log in"}</button></form>{message&&<p className="notice" style={{marginTop:16}}>{message}</p>}<p className="muted" style={{fontSize:13,marginTop:20}}>{mode==="signup"?"Already have an account? ":"New to ClipForge? "}<a href={mode==="signup"?"/login":"/signup"} style={{color:"#b6a8ff"}}>{mode==="signup"?"Log in":"Create an account"}</a></p></section></div></main>;
}