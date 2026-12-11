function reply(data,status=200){return new Response(JSON.stringify(data),{status,headers:{"content-type":"application/json; charset=utf-8","cache-control":"private, no-store","x-content-type-options":"nosniff"}})}
export default {async fetch(request,env){
 const u=new URL(request.url);
 if(request.method==="GET"&&u.pathname==="/health")return reply({ok:true,service:"vietnam-offline-map-api",authConfigured:!!env.MAP_API_TOKEN});
 if(!env.MAP_API_TOKEN||request.headers.get("authorization")!==`Bearer ${env.MAP_API_TOKEN}`)return reply({error:"unauthorized"},401);
 if(request.method!=="GET")return reply({error:"method_not_allowed"},405);
 const key=u.pathname==="/catalog"?"catalog.json":u.pathname.startsWith("/objects/")?decodeURIComponent(u.pathname.slice(9)):null;
 if(!key||key.includes("..")||key.startsWith("/"))return reply({error:"not_found"},404);
 const obj=await env.MAPS.get(key);if(!obj)return reply({error:"not_found"},404);
 const h=new Headers();obj.writeHttpMetadata(h);h.set("etag",obj.httpEtag);h.set("cache-control","private, no-store");h.set("x-content-type-options","nosniff");
 return new Response(obj.body,{headers:h});
}};
