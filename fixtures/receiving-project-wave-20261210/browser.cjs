'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {createHash} = require('node:crypto');
const {chromium, firefox, webkit} = require('./tools/node_modules/playwright');
const [root, engine, receipt] = process.argv.slice(2);
assert(['chromium', 'firefox', 'webkit'].includes(engine));
const dist=path.resolve(root,'dist');
const server=http.createServer((req,res)=>{
  const parsed=new URL(req.url,'http://127.0.0.1');
  const candidate=path.resolve(dist,'.'+decodeURIComponent(parsed.pathname));
  if(!candidate.startsWith(dist+path.sep) && candidate!==dist){res.writeHead(403);res.end();return;}
  const file=fs.existsSync(candidate)&&fs.statSync(candidate).isFile()?candidate:path.join(dist,'index.html');
  const type={'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.json':'application/json'}[path.extname(file)]||'application/octet-stream';
  res.writeHead(200,{'Content-Type':type});res.end(fs.readFileSync(file));
});
(async()=>{
 let browser;
 const result={engine,checks:[],status:'UNKNOWN',node:process.version};
 try {
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const port=server.address().port;
  browser=await ({chromium,firefox,webkit}[engine]).launch({headless:true});
  result.browserVersion=browser.version();
  const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  await page.goto(`http://127.0.0.1:${port}/`);
  const input=page.getByPlaceholder("What's your name?");await input.waitFor();
  const go=page.getByRole('button',{name:'Go',exact:true});assert.equal(await go.isDisabled(),true);result.checks.push('empty input disables Go');
  await input.fill('DepLoom Wave');await go.click();
  await page.getByText('Hi, DepLoom Wave',{exact:true}).waitFor();
  assert.match(page.url(),/\/hi\/DepLoom(?:%20| )Wave$/);result.checks.push('name input navigates to encoded dynamic route');
  await page.getByRole('button',{name:'Back',exact:true}).click();await input.waitFor();result.checks.push('Back restores home route');
  await input.fill('Кириллица & slash /');await input.press('Enter');
  await page.getByText('Hi, Кириллица & slash /',{exact:true}).waitFor();result.checks.push('Enter preserves Unicode and reserved path characters');
  const css=await page.locator('button').first().evaluate(element=>getComputedStyle(element).display);assert.notEqual(css,'none');
  assert.deepEqual(errors,[]);result.checks.push('production CSS button visible; no page errors');
  result.assets=fs.readdirSync(path.join(dist,'assets')).sort().map(file=>{const b=fs.readFileSync(path.join(dist,'assets',file));return {file,bytes:b.length,sha256:createHash('sha256').update(b).digest('hex')};});
  result.status='PASS';
 } catch(e){result.status='FAIL';result.error=String(e);process.exitCode=1;}
 finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));fs.writeFileSync(receipt,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify(result));}
})();
