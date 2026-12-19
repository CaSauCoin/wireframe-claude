# WireFrame plugin for Claude

Work on [WireFrameEDA](https://wireframe.com.vn/eda) (PCB design) and [WireFrameShape](https://wireframe.com.vn/shape) (parametric 3D CAD) from Claude, through each app's own MCP server. The plugin can also take a product from your requirement to checked designs, and hold a [design meeting](https://wireframe.com.vn/meeting-room) where Claude is the project manager, each app's AI agent, Penalty, takes a seat, and you decide.

It runs in the Claude desktop app's Code tab or the `claude` CLI, on Linux and macOS. Windows is not supported yet.

## Install

```bash
claude plugin marketplace add CaSauCoin/wireframe-claude
claude plugin install wireframe@wireframe
```

Then type `/wireframe:init` in a folder. It checks that the apps answer and sets the folder up.

You also need the apps: [WireFrameEDA](https://wireframe.com.vn/download) and [WireFrameShape](https://wireframe.com.vn/shape/download), signed in to one free WireFrame account. Each tool call counts as an MCP call on that account. 200 calls a month are free, in one balance for both apps ([pricing](https://wireframe.com.vn/pricing)).

## Read more

- **The plugin in full** (its commands, meeting rooms, safety and tests): [wireframe/README.md](wireframe/README.md)
- **The meeting room:** https://wireframe.com.vn/meeting-room
- **Connecting another AI client over MCP:** https://wireframe.com.vn/eda/docs/ai/mcp/
- **Website:** https://wireframe.com.vn

## Licence

The plugin's source is under the MIT licence ([LICENSE](LICENSE)). It covers this code only. It grants no rights to the names WireFrame, WireFrameEDA, WireFrameShape or Penalty, and the apps keep their own terms.
