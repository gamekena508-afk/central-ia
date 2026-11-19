"use strict";
/* Smoke de UI responsiva: APENAS LEITURA; nao faz POST nem revisao. */
const fs = require("fs");
const path = require("path");
const { chromium } = require("C:/Users/nasci/Documents/Projetos/Zinvoco/web-next/node_modules/playwright-core");
const base = "http://127.0.0.1:18766";
const edge = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const root = path.resolve(__dirname, "..");
const artifacts = path.join(root, "data", "experimentos", "datasets",
   "celia", "piper-expressivo-v1-v2", "auditoria-20261119");
(async function() {
 if (!fs.existsSync(edge)) throw new Error("Edge indisponivel");
 const browser = await chromium.launch({executablePath:edge, headless:true,
   args:["--no-first-run","--disable-extensions"]});
 let failures=[];
 try{
  for(const device of [
   {name:"mobile",width:390,height:844},
   {name:"tablet",width:768,height:1024},
   {name:"desktop",width:1440,height:900}
  ]){
   const page=await browser.newPage({viewport:{width:device.width,height:device.height}});
   page.on("pageerror",err=>failures.push(device.name+" js "+err.message));
   await page.goto(base,{waitUntil:"domcontentloaded",timeout:30000});
   await page.waitForFunction(()=>document.querySelector("#total-script").textContent.includes("907"),null,{timeout:15000});
   const overflow=await page.evaluate(()=>document.documentElement.scrollWidth > window.innerWidth+1);
   if(overflow)failures.push(device.name+" horizontal overflow");
   await page.screenshot({path:path.join(artifacts,"ui-smoke-"+device.name+".png"),fullPage:true});
   await page.locator("button[data-kind=benchmark]").click();
   await page.waitForFunction(()=>document.querySelector("#counter").textContent.includes("23"),null,{timeout:15000});
   const urls=await page.locator("#detail audio").evaluateAll(els=>els.map(x=>x.getAttribute("src")));
   if(urls.length!==2)failures.push(device.name+" expected 2 compare audio players, got "+urls.length);
   if(urls.length && !urls.includes("/media/reference"))failures.push(device.name+" reference audio missing");
   await page.locator("button[data-kind=script]").click();
   await page.locator("#search").fill("Julian");
   await page.waitForTimeout(400);
   const count=await page.locator("#counter").textContent();
   if(count.includes("907")) failures.push(device.name+" search did not filter");
   const status=await page.locator("#gate").textContent();
   if(!status.includes("bloqueado"))failures.push(device.name+" training gate not blocked");
   console.log("SMOKE",device.name,device.width+"x"+device.height, "overflow",overflow,
               "audio",urls.length, "filter",count, "gate",status);
   await page.close();
  }
 }finally{await browser.close();}
 if(failures.length){console.error("FAILURES",failures);process.exit(1);}
 console.log("SMOKE_OK responsive, comparison, filters, safe gate");
})().catch(e=>{console.error(e.stack||e);process.exit(1);});
