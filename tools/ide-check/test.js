// Run this VS Code integration test only via --extensionTestsPath, in the isolated lab.
const vscode = require('vscode')
const fs = require('fs')
const path = require('path')
const root = path.resolve(__dirname, '../../..')
const ide = path.join(root, 'lab/ide')
const target = fs.readFileSync(path.join(ide, 'handler'), 'utf8').trim()
const log = message => fs.appendFileSync(path.join(root, 'private/ide-events.txt'), message+'\n', {mode:0o600})
const delay = ms => new Promise(resolve => setTimeout(resolve, ms))
async function waitFor(test, n) {
  while (n-- > 0) {
    if (test()) return
    await delay(500)
  }
  throw Error('Timed out waiting for the debug check')
}
exports.run = async function () {
  log('VS Code '+vscode.version+' / trust '+vscode.workspace.isTrusted)
  if (!vscode.workspace.isTrusted || vscode.workspace.workspaceFile?.fsPath !== path.join(ide,'Lab.code-workspace')) throw Error('Wrong lab workspace')
  const doc = await vscode.workspace.openTextDocument(target)
  const index = doc.getText().split('\n').findIndex((s,i) => i>=679 && i<690 && s.includes('IOSElement w = findEle(selector, pathValue);'))
  if (index !== 684) throw Error('Unexpected source version')
  const editor=await vscode.window.showTextDocument(doc)
  const bp=new vscode.SourceBreakpoint(new vscode.Location(doc.uri,new vscode.Position(index,0)))
  editor.revealRange(bp.location.range, vscode.TextEditorRevealType.InCenter)
  const java = vscode.extensions.getExtension('redhat.java')
  const debug = vscode.extensions.getExtension('vscjava.vscode-java-debug')
  if (!java || !debug) throw Error('Java extensions missing')
  await java.activate()
  await debug.activate()
  log('Java extensions active')
  const cfg = JSON.parse(fs.readFileSync(vscode.workspace.workspaceFile.fsPath,'utf8')).launch.configurations.find(x=>x.request==='launch')
  let session, done=false, failure=false, handling=false, ended=false
  const stop = vscode.debug.onDidTerminateDebugSession(s=>{if(session && s.id===session.id) ended=true})
  const tracker = vscode.debug.registerDebugAdapterTrackerFactory('java', {
    createDebugAdapterTracker(s) {
      if (s.name!==cfg.name) return
      session=s
      log('Java launch requested')
      return {async onDidSendMessage(m) {
        if (m.type==='response' && m.command==='launch') log('Launch success '+m.success)
        if (m.type!=='event' || m.event!=='stopped' || handling) return
        handling=true
        const threadId = m.body.threadId
        try {
          const frame=(await s.customRequest('stackTrace',{threadId,levels:1})).stackFrames[0]
          if (m.body.reason!=='breakpoint' || frame.line!==685 || frame.source?.name!=='IOSStepHandler.java' || !frame.name.includes('isExistEle')) throw Error('Unexpected stop')
          log('Breakpoint hit in IOSStepHandler.isExistEle at IOSStepHandler.java line 685')
          const scopes=(await s.customRequest('scopes',{frameId:frame.id})).scopes
          const names=[]
          for (const scope of scopes.filter(q=>!q.expensive)) {
            const vars=(await s.customRequest('variables',{variablesReference:scope.variablesReference})).variables
            for (const v of vars) {
              if (['selector','pathValue','expect','hasEle'].includes(v.name)) {
                names.push(v.name)
                const safe=/^("?nsPredicate"?|true|false|"type == 'XCUIElementTypeCell' AND label == '(界面与显示|通知)'")$/.test(v.value)
                log(v.name+' = '+(safe?v.value:'[redacted]'))
              }
            }
          }
          if (!['selector','pathValue','expect'].every(n=>names.includes(n))) throw Error('Missing locals')
          await delay(1200)
          done=true
        } catch { failure=true;log('Unconfirmed breakpoint or locals') }
        finally {
          vscode.debug.removeBreakpoints([bp])
          await s.customRequest('continue',{threadId})
          log('Continued')
        }
      }}
    }
  })
  try {
    vscode.debug.addBreakpoints([bp])
    log('Ready to launch')
    const signal=path.join(root,'private/ide-start')
    await waitFor(()=>fs.existsSync(signal) && (Date.now()-fs.statSync(signal).mtimeMs)<20000,320)
    fs.unlinkSync(signal)
    if (!await vscode.debug.startDebugging(vscode.workspace.workspaceFolders[0],cfg)) throw Error('Launch rejected')
    await waitFor(()=>done||ended||failure,400)
    if (!done) throw Error('No verified breakpoint')
    await waitFor(()=>fs.existsSync(path.join(root,'private/ide-finished')),140)
  } finally {
    if (session && !ended) await vscode.debug.stopDebugging(session)
    vscode.debug.removeBreakpoints([bp])
    tracker.dispose()
    stop.dispose()
    log('IDE test finished')
  }
}
