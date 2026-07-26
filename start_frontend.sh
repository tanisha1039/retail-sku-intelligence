#!/bin/bash

# Exit on any error
set -e

echo "=== Starting Retail SKU Intelligence Platform Frontend Setup ==="

# Navigate to frontend directory
cd frontend

# Install node packages
echo "Installing Node.js dependencies..."
npm install

# Start Vite React server
echo "Starting Frontend Dev Server..."
npm run dev
