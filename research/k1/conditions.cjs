'use strict';
// Research reader for explicitly supplied, single-file samples. Never resolve a
// recipient module or execute its code. Positive findings are review prompts.
const {manifest,managers} = require('./matrix.cjs');
const query = '@tanstack/react-query', pw = '@playwright/test';
const cards = new Map([
  [query, 'tanstack-query5-object-signatures'],
  ['axios', 'axios1-interceptor-headers'],
  [pw, 'playwright157-accessibility-snapshot'],
]);
function inspect(ts, transition, text) {
  const {package:name, from, to, manager, managerVersion, aliases} = transition;
  const unknown = reason => ({status:'UNKNOWN',reason});
  if (!cards.has(name) || from !== manifest('base').dependencies[name] ||
      to !== manifest('target').dependencies[name]) return unknown('UNTESTED_PAIR');
  if (typeof manager !== 'string' || !Object.hasOwn(managers,manager) || managers[manager][0] !== managerVersion || aliases !== false)
    return unknown('UNVERIFIED_PROFILE');
  if (typeof text !== 'string' || Buffer.byteLength(text)>131072) return unknown('INPUT_SCOPE');
  if (ts.version !== '5.9.2') return unknown('PARSER_VERSION');
  const file=ts.createSourceFile('sample.tsx',text,ts.ScriptTarget.Latest,true);
  if (file.parseDiagnostics.length) return unknown('PARSE_ERROR');
  const host={getSourceFile:n=>n===file.fileName?file:undefined, getDefaultLibFileName:()=>'',
    writeFile:()=>{},getCurrentDirectory:()=>'',getDirectories:()=>[],getCanonicalFileName:x=>x,
    fileExists:()=>false,readFile:()=>undefined,useCaseSensitiveFileNames:()=>true,getNewLine:()=>'\n'};
  const checker=ts.createProgram([file.fileName],{noLib:true,noResolve:true,types:[],jsx:ts.JsxEmit.Preserve},host).getTypeChecker();
  const symbol=n=>checker.getSymbolAtLocation(n);
  const imports=new Map(), reassigned=new Set();
  function walk(n,visit){ visit(n); ts.forEachChild(n,child=>{walk(child,visit);}); }
  walk(file,node=>{
    if (ts.isBinaryExpression(node) && node.operatorToken.kind>=ts.SyntaxKind.FirstAssignment &&
        node.operatorToken.kind<=ts.SyntaxKind.LastAssignment && ts.isIdentifier(node.left))
      reassigned.add(symbol(node.left));
    if (!ts.isImportDeclaration(node) || node.moduleSpecifier.text!==name) return;
    const c=node.importClause;
    if (!c || c.isTypeOnly) return;
    if (c.name) imports.set(symbol(c.name),'default');
    if(c.namedBindings && ts.isNamedImports(c.namedBindings))
      for(const binding of c.namedBindings.elements) if(!binding.isTypeOnly)
        imports.set(symbol(binding.name),(binding.propertyName||binding.name).text);
  });
  const imported=(n,key)=>ts.isIdentifier(n) && !!symbol(n) &&
    !reassigned.has(symbol(n)) && imports.get(symbol(n))===key;
  const prop=(n,key)=>ts.isPropertyAccessExpression(n) && !n.questionDotToken && n.name.text===key;
  function instance(n,kind) {
    if(!ts.isIdentifier(n) || reassigned.has(symbol(n))) return false;
    const ds=symbol(n)?.declarations;
    if(ds?.length!==1 || !ts.isVariableDeclaration(ds[0]) || !(ds[0].parent.flags & ts.NodeFlags.Const)) return false;
    const init=ds[0].initializer;
    if(!init) return false;
    return kind==='axios' ? ts.isCallExpression(init) && prop(init.expression,'create') &&
      imported(init.expression.expression,'default') :
      ts.isNewExpression(init) && imported(init.expression,'QueryClient');
  }
  const sites=[];
  function record(node,signal) {
    if(sites.length<8) sites.push({signal,line:file.getLineAndCharacterOfPosition(node.getStart(file)).line+1});
  }
  walk(file,node=>{
    if(!ts.isCallExpression(node) || node.questionDotToken) return;
    const fn=node.expression,args=node.arguments;
    if(name===query && args.length>=2 && ts.isArrayLiteralExpression(args[0]) &&
        (imported(fn,'useQuery') || (prop(fn,'fetchQuery') && instance(fn.expression,'client'))))
      record(node,'POSITIONAL_ARRAY_KEY');
    if(name==='axios' && prop(fn,'use') && prop(fn.expression,'request') && prop(fn.expression.expression,'interceptors')){
      const owner=fn.expression.expression.expression, cb=args[0];
      if(!(imported(owner,'default')||instance(owner,'axios')) || !cb ||
         !(ts.isArrowFunction(cb)||ts.isFunctionExpression(cb))) return;
      const param=cb.parameters[0]?.name;
      if(!param || cb.parameters[0].dotDotDotToken || !ts.isIdentifier(param) || !symbol(param) || reassigned.has(symbol(param))) return;
      walk(cb.body,n=>{
        if(ts.isBinaryExpression(n) && n.operatorToken.kind===ts.SyntaxKind.EqualsToken &&
           prop(n.left,'headers') && ts.isIdentifier(n.left.expression) &&
           symbol(n.left.expression)===symbol(param) && ts.isObjectLiteralExpression(n.right))
          record(n,'REPLACE_REQUEST_HEADERS');
      });
    }
    if(name===pw && imported(fn,'test')){
      const cb=args.at(-1);
      if(!cb || !(ts.isArrowFunction(cb)||ts.isFunctionExpression(cb)))return;
      const binding=cb.parameters[0]?.name;
      if(!binding || cb.parameters[0].dotDotDotToken || !ts.isObjectBindingPattern(binding))return;
      const page=binding.elements.find(e=>!e.dotDotDotToken && !e.initializer &&
        ts.isIdentifier(e.name) && (e.propertyName||e.name).text==='page')?.name;
      if(!page || !symbol(page) || reassigned.has(symbol(page)))return;
      walk(cb.body,n=>{
        if(ts.isCallExpression(n) && prop(n.expression,'snapshot') &&
           prop(n.expression.expression,'accessibility') && ts.isIdentifier(n.expression.expression.expression) &&
           symbol(n.expression.expression.expression)===symbol(page))record(n,'PAGE_ACCESSIBILITY_SNAPSHOT');
      });
    }
  });
  if(!sites.length)return unknown('NO_BOUND_SITE');
  return {status:'REVIEW',recordId:cards.get(name),authority:'SYNTAX_ONLY',failureProven:false,sites};
}
module.exports={inspect};
