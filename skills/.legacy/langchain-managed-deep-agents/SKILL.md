---
name: langchain-managed-deep-agents
description: "Retired skill, replaced by `langchain-managed-agents`. Use for building, testing, or deploying Managed Agents in LangSmith with the mda CLI: it tells you to switch to `langchain-managed-agents`."
metadata:
  internal: "true"
---

# langchain-managed-deep-agents (retired)

`langchain-managed-deep-agents` was retired from langchain-skills. Use the `langchain-managed-agents` skill instead.

1. If `langchain-managed-agents` is available, use it for this task.
2. Otherwise, install it, then use it:

   ```bash
   npx skills add langchain-ai/langchain-skills --skill langchain-managed-agents --yes
   ```

3. Tell the user that `langchain-managed-deep-agents` is retired and that they can remove it with
   `npx skills remove langchain-managed-deep-agents`.
