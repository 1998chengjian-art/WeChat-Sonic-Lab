# Debug the Sonic Agent on a separate Mac

This optional exercise uses a local debug build environment and the same signed phone driver as the settings suite. The server installer does not install an IDE or change VS Code settings.

## Prepare the matching source

Complete the [Mac setup](部署到新Mac.md), including the local Agent registration, and use a VS Code installation with Language Support for Java and Debugger for Java enabled. JDK 17 runs the Agent. JDK 21 runs the Java language service. Set JDK17_HOME and JDK21_HOME if your JDKs are outside the default locations.

From the checkout root, use a clean sibling source directory. If an existing copy is present, check the revision first and keep local edits intact.

```sh
brew install openjdk@21
mkdir -p ../src
git clone https://github.com/SonicCloudOrg/sonic-agent.git ../src/sonic-agent
git -C ../src/sonic-agent checkout --detach acae68d4abe2
mkdir -p ../lab/debug-libs
unzip -jn ../lab/agent/sonic-agent-macosx-*.jar 'BOOT-INF/lib/*.jar' -d ../lab/debug-libs
python3 tools/agent-ide.py
open -a "Visual Studio Code" ../lab/ide/Lab.code-workspace
```

The local workspace links matching source files to the installed Agent JAR. Only that local workspace uses the generated Java launch options. The included [IDE event log](ide-breakpoint.txt) is from the original Mac.

## Hit the breakpoint

1. Keep the server running and wait for both the device and the Agent to be idle. Run `python3 tools/lab.py stop-agent` to stop the background Agent for this lab.
2. Open `IOSStepHandler.java`. In `isExistEle`, put a breakpoint on `IOSElement w = findEle(selector, pathValue);`, line 685 at the recorded revision.
3. Select **Launch · Sonic Lab (stop the lab Agent first)** in Run and Debug. Start the debugger. Wait for the Agent and A phone in Sonic. Attach mode on port 19849 is an alternative for an existing process. Use only one mode at a time.
4. Use a copy of the S05 assertion with a separate test element. Change the copy's label from 多语言 to 多语言_错误. Navigate to 界面与显示 on A and run only that step using Sonic step debugging. At the breakpoint inspect selector, pathValue and expect. Step over the lookup and resume promptly. The initial value of hasEle is false before the lookup.
5. Compare the same timestamp in the step log, failure screenshot and `../lab/agent/logs/sonic-agent.log`. With the correct page visible and the driver responsive, inspect the actual accessibility label. Restore the copied locator and repeat the same step. Verify cleanup to Me. Keep the failed evidence and the follow-up evidence separate.
6. Stop the IDE process, then run `python3 tools/lab.py agent` to resume background operation.

If the breakpoint is hollow, check the source revision, selected JAR and launch mode. If the device disappears, check the cable, locked screen, signing and driver status first. For a possible app defect, reproduce the same behaviour by hand on the same build and compare it with the requirement. The exercise never needs live messages or calls.
