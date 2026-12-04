# Run evidence

## Ubuntu VM

- [Terminal image](ubuntu_vm_curl.png) rendered from the [actual curl and pytest transcript](ubuntu_curl_output.txt) captured inside Ubuntu 26.04.1 LTS on WSL 2. FastAPI ran in mock mode.
- [Mock-mode API screenshot](ubuntu_vm_api_response.png) showing the HTTP 200 response to `POST /linkedin` from the same Ubuntu instance.
- [n8n dry-run output](ubuntu_n8n_dry_run.txt) from the imported workflow. A local mock Slack webhook received the review draft, and the workflow appended a CSV row with route `slack_review` and status `ok`.

## Windows

- [Local verification results](local_verification.txt) for individual n8n nodes, scheduled execution, workflow routes, and the missing OpenAI key error.
- [n8n workflow canvas](windows_n8n_canvas.png)
- [AutoGen Microservice node JSON output in n8n](windows_n8n_node_output.png)
- [FastAPI POST /linkedin returning HTTP 200](windows_api_response.png)
- [Curl transcript](windows_curl_output.txt) from Git Bash on Windows, covering health, a valid draft request, and invalid input
- [Health response](health.json) and [structured LinkedIn draft response](linkedin_response.json)
- [CSV log from four n8n executions](windows_n8n_run_log.csv) covering dry run, low confidence, LinkedIn-ready routing, and an upstream HTTP 503
- [Slack delivery acknowledgment](windows_slack_delivery.json) and [live dry-run CSV entry](windows_slack_delivery.csv)
- [Draft-review message in Slack](Capture.JPG)

The Windows workflow checks use the n8n engine and the FastAPI mock model. The routing tests used a local HTTP receiver for Slack and for the LinkedIn-ready branch. A separate dry run delivered one review message to Slack through the configured Incoming Webhook. Slack returned `ok`, and n8n logged the `slack_review` route with status `ok`.
