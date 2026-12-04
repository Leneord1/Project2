# Windows run evidence

- [n8n workflow canvas](windows_n8n_canvas.png)
- [AutoGen Microservice node JSON output in n8n](windows_n8n_node_output.png)
- [FastAPI POST /linkedin returning HTTP 200](windows_api_response.png)
- [Health response](health.json) and [structured LinkedIn draft response](linkedin_response.json)
- [CSV log from four n8n executions](windows_n8n_run_log.csv) covering dry run, low confidence, LinkedIn-ready routing, and an upstream HTTP 503
- [Slack delivery acknowledgment](windows_slack_delivery.json) and [live dry-run CSV entry](windows_slack_delivery.csv)
- [Draft-review message in Slack](Capture.JPG)

The Windows workflow checks use the n8n engine and the FastAPI mock model. The routing tests used a local HTTP receiver for Slack and for the LinkedIn-ready branch. A separate dry run delivered one review message to Slack through the configured Incoming Webhook. Slack returned `ok`, and n8n logged the `slack_review` route with status `ok`.
