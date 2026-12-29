#!/usr/bin/env node
// stdio entry point: `npx fundingkit-mcp`, or "command": "fundingkit-mcp" in an MCP client config.
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js'
import { createServer } from './server.js'

await createServer().connect(new StdioServerTransport())
