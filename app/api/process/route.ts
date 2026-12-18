import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
export const runtime="nodejs";
export const maxDuration=30;
export async function POST(request:Request){
 const supabase=await createClient();
 const {data:{user},error:authError}=await supabase.auth.getUser();
 if(authError||!user)return NextResponse.json({error:"Please sign in again."},{status:401});
 const body=await request.json().catch(()=>null) as {projectId?:string}|null;
 if(!body?.projectId)return NextResponse.json({error:"Missing project ID."},{status:400});
 const {data:project,error}=await supabase.from("projects").select("id,user_id,source_path,status,title").eq("id",body.projectId).eq("user_id",user.id).single();
 if(error||!project?.source_path)return NextResponse.json({error:"Project or source video not found."},{status:404});
 const workerUrl=process.env.CLIPFORGE_WORKER_URL,workerSecret=process.env.CLIPFORGE_WORKER_SECRET;
 if(!workerUrl||!workerSecret)return NextResponse.json({error:"Video processing is not configured yet. The processing worker and its API keys must be deployed first."},{status:503});
 const {data:signed,error:signedError}=await supabase.storage.from("source-videos").createSignedUrl(project.source_path,3600);
 if(signedError||!signed?.signedUrl)return NextResponse.json({error:"Could not access the uploaded video."},{status:500});
 const {error:updateError}=await supabase.from("projects").update({status:"queued"}).eq("id",project.id).eq("user_id",user.id);
 if(updateError)return NextResponse.json({error:updateError.message},{status:500});
 try{
  const response=await fetch(`${workerUrl.replace(/\\/$/,"")}/process`,{method:"POST",headers:{"content-type":"application/json","x-clipforge-secret":workerSecret},body:JSON.stringify({project_id:project.id,user_id:user.id,title:project.title,source_url:signed.signedUrl}),signal:AbortSignal.timeout(20000)});
  if(!response.ok){const details=await response.text();await supabase.from("projects").update({status:"failed"}).eq("id",project.id);return NextResponse.json({error:`Processing worker rejected the job: ${details.slice(0,300)}`},{status:502});}
  return NextResponse.json({ok:true,status:"queued",message:"Video queued. You can leave this page while clips are generated."});
 }catch{await supabase.from("projects").update({status:"failed"}).eq("id",project.id);return NextResponse.json({error:"Could not reach the processing worker. Check that it is deployed and awake."},{status:502});}
}