<div align="center">
  <h1>Smart City Traffic Monitor</h1>
  <p><strong>AI-Powered Vehicle Tracking & License Plate Recognition Dashboard</strong></p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.12-blue?style=for-the-badge&logo=python" alt="Python" />
    <img src="https://img.shields.io/badge/React-20.0-cyan?style=for-the-badge&logo=react" alt="React" />
    <img src="https://img.shields.io/badge/FastAPI-0.100+-009688?style=for-the-badge&logo=fastapi" alt="FastAPI" />
    <img src="https://img.shields.io/badge/YOLOv11-Vision-red?style=for-the-badge&logo=yolo" alt="YOLOv11" />
    <img src="https://img.shields.io/badge/Docker-Enabled-2496ED?style=for-the-badge&logo=docker" alt="Docker" />
  </p>
</div>

---

## Overview

The **Smart City Traffic Monitor** is an end-to-end, full-stack computer vision application designed to monitor traffic, track vehicles, and detect license plates in real-time. Built with a modern **React** frontend and a highly concurrent **FastAPI** backend, the system leverages an ensemble of state-of-the-art vision models to deliver high accuracy and performance.

Whether deployed on a local machine, an AWS instance, or Hugging Face Spaces, the application provides a centralized hub for smart city traffic surveillance.

### Key Features

* **Real-Time Video Streaming**: Low-latency live video feed to the frontend using **WebSockets**.
* **Advanced Vehicle Tracking**: Utilizes **YOLOv8** (COCO pretrained) combined with **ByteTrack** for assigning and maintaining unique IDs per vehicle across frames.
* **Intelligent Line Crossing**: Configurable virtual tripwires to detect and log direction and speed events.
* **Ensemble ANPR Pipeline**: A robust automatic number plate recognition system combining **YOLOv11**, custom YOLOv8 weights, and fallback Haar Cascades to achieve maximum recall.
* **Dual-OCR Text Extraction**: Employs both **EasyOCR** and **Tesseract OCR** with confidence-based scoring and strict dictionary validation.
* **Modern UI/UX**: A responsive, dark-themed **React (Vite)** dashboard with real-time metric analytics, logging, and searchable database tables.
* **Enterprise Database**: Data persistence powered by **Microsoft SQL Server** via SQLAlchemy ORM.
* **Production Ready**: Fully containerized with a Multi-Stage **Docker** build and `docker-compose`.

---

## Architecture

```mermaid
graph TD
    A[Video Source / RTSP / MP4] --> B[FastAPI Backend Processor]
    B --> C{YOLOv8 + ByteTrack}
    C -->|Vehicle Detected| D[Virtual Tripwire]
    D -->|Crossed| E[License Plate Detection]
    E -->|Ensemble: YOLOv11 + v8| F[Region Isolation]
    F --> G[Dual OCR: EasyOCR + Tesseract]
    G --> H[(SQL Server DB)]
    
    B <-->|WebSockets (Live Feed)| I[React Frontend]
    H <-->|REST API (Analytics)| I
```

---

## Repository Structure

```text
smart-city-traffic
├── backend/                 # FastAPI REST service & WebSockets
│   ├── api/                 # API routers and WS endpoints
│   ├── core/                # Vision pipeline (YOLO, OCR, Trackers)
│   ├── database/            # SQLAlchemy models & CRUD operations
│   └── models/              # Neural Network Weights (.pt files)
├── frontend/                # React.js Vite Dashboard
│   ├── src/components/      # Reusable UI widgets
│   ├── src/pages/           # Application views (Live, Analytics, DB)
│   └── package.json            # Node dependencies
├── docker/                  # Docker setup scripts and configs
├── data/                    # Local storage for sample videos and outputs
├── Dockerfile               # Multi-stage Docker build for deployment
└── docker-compose.yml       # Orchestration for multi-container deployments
```

---

## Tech Stack

| Category | Technologies Used |
|----------|-------------------|
| **Frontend** | React (Vite.js), Tailwind CSS, Lucide Icons |
| **Backend API** | FastAPI, Uvicorn, WebSockets, Pydantic |
| **Computer Vision** | OpenCV, Ultralytics (YOLOv8/YOLOv11), ByteTrack |
| **OCR Engine** | EasyOCR, Tesseract OCR |
| **Database** | Microsoft SQL Server, SQLAlchemy, pyodbc |
| **Deployment** | Docker, Docker Compose, Git LFS |

---

## Quick Start (Local Setup)

### Prerequisites

* **Python 3.10+** and **Node.js 20+**
* **Microsoft SQL Server Express** (running on `localhost\SQLEXPRESS`)
* **ODBC Driver 17 for SQL Server**

### 1. Backend Setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # (or .venv\Scripts\activate on Windows)
pip install -rt requirements.txt

# Run the FastAPI server
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Frontend Setup

```bash
cd frontend
npm install

# Start the Vite development server
npm run dev
```
The React dashboard will be available at [`http://localhost:5173`](http://localhost:5173).

---

## Docker Deployment

The application is fully containerized, making it trivial to deploy to cloud providers (AWS EC2, DigitalOcean) or **Hugging Face Spaces**.

### Run via Docker Compose

```bash
docker-compose up --build -d
```
> **Note:** The compose file includes the SQL server and the combined React/FastAPI container. The application will be accessible at `http://localhost:8000`.

### Deploying to Hugging Face Spaces
If you are deploying to a Docker Space on Hugging Face, simply push the repository. **Make sure to add the following metadata to your Hugging Face `README.md` to expose the correct port:**

```markdown
---
title: Smart City Traffic Monitor
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 8000
---
```

---

## Database Schema

* **`vehicle_events`**: Logs every time a vehicle crosses the virtual detection line. Stores timestamp, vehicle type, confidence, and associated plate ID.
* **`license_plates`**: A registry of unique license plates detected by the OCR engine, tracking OCR confidence, first seen, and last seen timestamps.
* **`app_logs`**: System operational logs for debugging and auditing.

---

## Future Roadmap

* [ ] Add cloud-native PostgreSQL support via AWS RDS.
* [ ] Implement hardware acceleration bindings (TensorRT/CUDA) in the Docker container.
* [ ] Multi-camera (RTSP) concurrent feed support.
* [ ] Time-series predictive analytics for traffic congestion forecasting.

---

<p align="center">
  <i>Developed with ❤️ for Smart City Infrastructures.</i>
</p>
