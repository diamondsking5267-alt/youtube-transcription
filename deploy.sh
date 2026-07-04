#!/bin/bash
# ============================================================
# Content Factory - Automated Deployment Script
# ============================================================
# Deploys n8n + PostgreSQL + Redis + Content API
# Tested on: Ubuntu 22.04/24.04 LTS
#
# Usage:
#   chmod +x deploy.sh
#   ./deploy.sh
#
# ============================================================

set -euo pipefail

# ============================================================
# Configuration
# ============================================================

COMPOSE_FILE="docker-compose.yml"
ENV_FILE=".env"
ENV_EXAMPLE=".env.example"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# ============================================================
# Helper Functions
# ============================================================

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

check_command() {
    if command -v "$1" &> /dev/null; then
        return 0
    else
        return 1
    fi
}

# ============================================================
# Pre-flight Checks
# ============================================================

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}  Content Factory Deployment Script     ${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# Check if running as root or with sudo
if [[ $EUID -ne 0 ]]; then
    log_warning "This script may need sudo privileges for some operations."
    log_info "If prompted, please enter your password."
    echo ""
fi

# ============================================================
# Step 1: System Update
# ============================================================

log_info "Step 1: Updating system packages..."

if check_command apt-get; then
    sudo apt-get update -qq
    sudo apt-get upgrade -y -qq
    log_success "System packages updated"
else
    log_warning "apt-get not found. Skipping system update."
fi

# ============================================================
# Step 2: Install Docker
# ============================================================

log_info "Step 2: Checking Docker installation..."

if check_command docker; then
    DOCKER_VERSION=$(docker --version | cut -d' ' -f3 | tr -d ',')
    log_success "Docker already installed: $DOCKER_VERSION"
else
    log_info "Installing Docker..."
    
    if check_command apt-get; then
        # Install prerequisites
        sudo apt-get install -y -qq \
            apt-transport-https \
            ca-certificates \
            curl \
            gnupg \
            lsb-release
        
        # Add Docker GPG key
        sudo mkdir -p /etc/apt/keyrings
        curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
        
        # Add Docker repository
        echo \
          "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
          $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
        
        # Install Docker
        sudo apt-get update -qq
        sudo apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin
        
        # Add current user to docker group
        sudo usermod -aG docker $USER
        
        log_success "Docker installed successfully"
        log_warning "You may need to log out and back in for group changes to take effect."
    else
        log_error "Cannot install Docker automatically. Please install Docker manually."
        exit 1
    fi
fi

# ============================================================
# Step 3: Install Docker Compose
# ============================================================

log_info "Step 3: Checking Docker Compose..."

if docker compose version &> /dev/null; then
    COMPOSE_VERSION=$(docker compose version | cut -d' ' -f4)
    log_success "Docker Compose already installed: $COMPOSE_VERSION"
elif check_command docker-compose; then
    COMPOSE_VERSION=$(docker-compose --version | cut -d' ' -f4 | tr -d ',')
    log_success "docker-compose already installed: $COMPOSE_VERSION"
else
    log_info "Installing Docker Compose plugin..."
    
    if check_command apt-get; then
        sudo apt-get install -y -qq docker-compose-plugin
        log_success "Docker Compose plugin installed"
    else
        # Install standalone binary
        COMPOSE_VERSION=$(curl -s https://api.github.com/repos/docker/compose/releases/latest | grep -o '"tag_name": "[^"]*' | cut -d'"' -f4)
        sudo curl -L "https://github.com/docker/compose/releases/download/${COMPOSE_VERSION}/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
        sudo chmod +x /usr/local/bin/docker-compose
        log_success "Docker Compose installed: $COMPOSE_VERSION"
    fi
fi

# ============================================================
# Step 4: Create Required Directories
# ============================================================

log_info "Step 4: Creating required directories..."

cd "$PROJECT_DIR"

# Create volume directories
mkdir -p n8n_data
mkdir -p postgres_data
mkdir -p redis_data
mkdir -p data
mkdir -p logs
mkdir -p init-scripts

# Create content-api directory if not exists
mkdir -p content-api

log_success "Directories created"

# ============================================================
# Step 5: Setup Environment File
# ============================================================

log_info "Step 5: Setting up environment configuration..."

if [[ -f "$ENV_FILE" ]]; then
    log_warning ".env file already exists. Skipping creation."
    log_warning "If you want to reset, delete .env and run this script again."
else
    if [[ -f "$ENV_EXAMPLE" ]]; then
        cp "$ENV_EXAMPLE" "$ENV_FILE"
        
        # Generate encryption key
        ENCRYPTION_KEY=$(openssl rand -hex 32 2>/dev/null || head -c 64 /dev/urandom | base64 | tr -d '=+/' | head -c 64)
        
        # Update encryption key in .env
        if [[ "$OSTYPE" == "darwin"* ]]; then
            sed -i '' "s/CHANGE_ME_GENERATE_WITH_OPENSSL/$ENCRYPTION_KEY/" "$ENV_FILE"
        else
            sed -i "s/CHANGE_ME_GENERATE_WITH_OPENSSL/$ENCRYPTION_KEY/" "$ENV_FILE"
        fi
        
        # Set restrictive permissions
        chmod 600 "$ENV_FILE"
        
        log_success ".env file created from template"
        log_success "Encryption key generated automatically"
    else
        log_error ".env.example not found. Cannot create .env file."
        log_error "Please create .env manually or provide .env.example"
        exit 1
    fi
fi

# ============================================================
# Step 6: Validate Configuration
# ============================================================

log_info "Step 6: Validating configuration..."

# Check for required variables
REQUIRED_VARS=(
    "N8N_PASSWORD"
    "POSTGRES_PASSWORD"
    "GEMINI_API_KEY"
    "TELEGRAM_BOT_TOKEN"
    "TELEGRAM_CHAT_ID"
)

MISSING_VARS=()

for var in "${REQUIRED_VARS[@]}"; do
    if ! grep -q "^${var}=" "$ENV_FILE" || grep -q "^${var}=.*CHANGE_ME\|^${var}=\s*$\|^${var}=your_" "$ENV_FILE"; then
        MISSING_VARS+=("$var")
    fi
done

if [[ ${#MISSING_VARS[@]} -gt 0 ]]; then
    log_warning "The following variables need to be configured:"
    for var in "${MISSING_VARS[@]}"; do
        echo -e "  ${YELLOW}- $var${NC}"
    done
    echo ""
    log_warning "Please edit .env file and fill in the required values."
    log_warning "Then run this script again."
    
    # Offer to open .env for editing
    read -p "Would you like to open .env for editing now? (y/n) " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        ${EDITOR:-nano} "$ENV_FILE"
    fi
else
    log_success "All required variables configured"
fi

# ============================================================
# Step 7: Create Dockerfile for Content API
# ============================================================

log_info "Step 7: Creating Dockerfile for Content API..."

if [[ ! -f "content-api/Dockerfile" ]]; then
    cat > content-api/Dockerfile << 'EOF'
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first (for Docker cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import httpx; httpx.get('http://localhost:8000/health')" || exit 1

# Run with uvicorn
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
EOF

    # Create requirements.txt if not exists
    if [[ ! -f "content-api/requirements.txt" ]]; then
        cat > content-api/requirements.txt << 'EOF'
fastapi>=0.109.0
uvicorn[standard]>=0.27.0
httpx>=0.27.0
pydantic>=2.5.0
sqlalchemy>=2.0.0
asyncpg>=0.29.0
redis>=5.0.0
python-dotenv>=1.0.0
python-multipart>=0.0.6
EOF
    fi

    # Create main.py if not exists
    if [[ ! -f "content-api/main.py" ]]; then
        cat > content-api/main.py << 'EOF'
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(
    title="Content Factory API",
    description="Content Factory processing API",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5678").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "content-factory-api"}

@app.get("/")
async def root():
    return {
        "service": "Content Factory API",
        "version": "1.0.0",
        "docs": "/docs"
    }
EOF
    fi

    log_success "Content API Dockerfile and files created"
else
    log_success "Content API Dockerfile already exists"
fi

# ============================================================
# Step 8: Build and Start Containers
# ============================================================

log_info "Step 8: Building and starting containers..."

# Check if docker-compose.yml exists
if [[ ! -f "$COMPOSE_FILE" ]]; then
    log_error "docker-compose.yml not found!"
    exit 1
fi

# Stop existing containers if running
log_info "Stopping existing containers..."
docker compose down --remove-orphans 2>/dev/null || true

# Build and start
log_info "Building images..."
docker compose build --no-cache

log_info "Starting services..."
docker compose up -d

log_success "Containers started successfully"

# ============================================================
# Step 9: Wait for Services
# ============================================================

log_info "Step 9: Waiting for services to be ready..."

# Function to check if service is ready
wait_for_service() {
    local service=$1
    local port=$2
    local max_wait=60
    local wait_interval=2
    local waited=0
    
    echo -n "Waiting for $service on port $port"
    
    while ! curl -s "http://localhost:$port" > /dev/null 2>&1; do
        if [[ $waited -ge $max_wait ]]; then
            echo ""
            log_warning "$service did not become ready within $max_wait seconds"
            return 1
        fi
        echo -n "."
        sleep $wait_interval
        waited=$((waited + wait_interval))
    done
    
    echo ""
    log_success "$service is ready"
    return 0
}

# Wait for PostgreSQL
wait_for_service "PostgreSQL" "5433"

# Wait for n8n
wait_for_service "n8n" "5678"

# Wait for Redis
if docker compose exec -T redis redis-cli ping | grep -q "PONG"; then
    log_success "Redis is ready"
else
    log_warning "Redis may not be ready yet"
fi

# ============================================================
# Step 10: Print Summary
# ============================================================

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  Deployment Complete!                  ${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo -e "Services are running:"
echo -e "  ${BLUE}n8n:${NC}         http://localhost:5678"
echo -e "  ${BLUE}PostgreSQL:${NC}  localhost:5433"
echo -e "  ${BLUE}Redis:${NC}       localhost:6379"
echo -e "  ${BLUE}Content API:${NC} http://localhost:8000"
echo ""
echo -e "Next steps:"
echo -e "  1. Open n8n: ${BLUE}http://localhost:5678${NC}"
echo -e "  2. Login with credentials from .env"
echo -e "  3. Import workflow files:"
echo -e "     - N8N_MAIN_WORKFLOW.json"
echo -e "     - TELEGRAM_ROUTING_WORKFLOW.json"
echo -e "  4. Configure credentials in n8n:"
echo -e "     - PostgreSQL"
echo -e "     - Google Sheets (if using)"
echo -e "  5. Test the workflow"
echo ""
echo -e "Useful commands:"
echo -e "  ${BLUE}docker compose logs -f${NC}        # View logs"
echo -e "  ${BLUE}docker compose ps${NC}              # Check status"
echo -e "  ${BLUE}docker compose restart${NC}         # Restart all"
echo -e "  ${BLUE}docker compose down${NC}            # Stop all"
echo ""

# Check if there are missing variables
if [[ ${#MISSING_VARS[@]} -gt 0 ]]; then
    log_warning "IMPORTANT: You still have unconfigured variables!"
    log_warning "Please edit .env and restart: docker compose restart"
fi
