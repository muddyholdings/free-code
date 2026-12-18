# Free.ai CLI instructions

Keep terminal UI separate from model input, session history, and scripted
output. Preserve approval prompts and the print and JSON command contracts.

Use Ansible for all Free.ai server operations. For changes involving the
service, consult the companion Free.ai web checkout's CLAUDE.md,
ansible/CLAUDE.md, ansible/docs/architecture-and-ops.md and docs/open-source.md.
The web playbook deploys the server portion only. CLI package releases follow
the separate Python and npm release procedures.
