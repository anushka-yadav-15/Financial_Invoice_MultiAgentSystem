# Google Cloud Run Deployment Script for Financial MAS (3 Services)
# As specified in PRD Section 9.2 & FR-42

param(
    [string]$ProjectId = "financial-mas-prod",
    [string]$Region = "us-central1",
    [string]$Repository = "financial-mas-repo"
)

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Deploying Financial Invoice Reconciliation MAS to Cloud Run" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Enable Required Services
Write-Host "Enabling Google Cloud APIs..." -ForegroundColor Yellow
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com --project $ProjectId

# 2. Build and Push 3 Containers to Artifact Registry
$BaseUrl = "$Region-docker.pkg.dev/$ProjectId/$Repository"

Write-Host "Building Service 1: Case Service (Google ADK)..." -ForegroundColor Yellow
docker build -t "$BaseUrl/case-service:latest" -f Dockerfile.case_service ..
docker push "$BaseUrl/case-service:latest"

Write-Host "Building Service 2: Verification Service (CrewAI A2A)..." -ForegroundColor Yellow
docker build -t "$BaseUrl/verification-service:latest" -f Dockerfile.verification_service ..
docker push "$BaseUrl/verification-service:latest"

Write-Host "Building Service 3: Tool Service (5 MCP Servers)..." -ForegroundColor Yellow
docker build -t "$BaseUrl/tool-service:latest" -f Dockerfile.tool_service ..
docker push "$BaseUrl/tool-service:latest"

# 3. Deploy Tool Service
Write-Host "Deploying Tool Service to Cloud Run..." -ForegroundColor Green
gcloud run deploy mas-tool-service `
    --image "$BaseUrl/tool-service:latest" `
    --region $Region `
    --platform managed `
    --allow-unauthenticated `
    --port 8002 `
    --project $ProjectId

$ToolUrl = (gcloud run services describe mas-tool-service --region $Region --format 'value(status.url)' --project $ProjectId)

# 4. Deploy CrewAI Verification Service
Write-Host "Deploying CrewAI Verification Service to Cloud Run..." -ForegroundColor Green
gcloud run deploy mas-verification-service `
    --image "$BaseUrl/verification-service:latest" `
    --region $Region `
    --platform managed `
    --allow-unauthenticated `
    --port 8001 `
    --project $ProjectId

$VerificationUrl = (gcloud run services describe mas-verification-service --region $Region --format 'value(status.url)' --project $ProjectId)

# 5. Deploy Google ADK Case Service
Write-Host "Deploying Case Service & Review UI to Cloud Run..." -ForegroundColor Green
gcloud run deploy mas-case-service `
    --image "$BaseUrl/case-service:latest" `
    --region $Region `
    --platform managed `
    --allow-unauthenticated `
    --port 8501 `
    --set-env-vars "A2A_VERIFICATION_URL=$VerificationUrl,MCP_TOOL_SERVICE_URL=$ToolUrl" `
    --project $ProjectId

$CaseUrl = (gcloud run services describe mas-case-service --region $Region --format 'value(status.url)' --project $ProjectId)

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Deployment Successful!" -ForegroundColor Green
Write-Host "Demo Case Service URL : $CaseUrl" -ForegroundColor White
Write-Host "A2A Verifier URL      : $VerificationUrl" -ForegroundColor White
Write-Host "MCP Tool Service URL  : $ToolUrl" -ForegroundColor White
Write-Host "==========================================================" -ForegroundColor Cyan

