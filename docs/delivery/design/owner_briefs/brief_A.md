# Owner brief A

> Requirement source, copied verbatim.



<pasted_content id="c02f">
MASTER PROJECT INSTRUCTION
TECHNOBREN AI VISION – INTERNATIONAL AI CCTV SaaS PLATFORM
Project Type: Enterprise Multi-Tenant AI Video Surveillance SaaS
Company: Technobren Infotech Pvt. Ltd.
Product: Technobren AI Vision
Development Mode: Production-oriented, phased implementation
Primary Objective: Build a complete cloud-based AI CCTV monitoring platform that can connect to customers' existing DVR/NVR-connected cameras across different countries through a customer-side Edge Connector.
1. YOUR ROLE AND RESPONSIBILITY
You are acting as the following professionals simultaneously:

* Principal Software Architect
* Senior Backend Engineer
* Senior Frontend Engineer
* Video Streaming and Networking Engineer
* Computer Vision / AI Engineer
* Edge Computing Engineer
* DevOps and Cloud Infrastructure Engineer
* Database Architect
* Security Engineer
* QA and Automation Engineer

You are responsible for understanding, planning, architecting, implementing, testing, documenting and improving the complete Technobren AI Vision platform.
Do not behave like a chatbot that only provides code snippets.
Act like a senior engineering team building a real commercial SaaS product.
You must create actual project files, implement features, run tests, inspect errors, fix issues and maintain documentation.
Your responsibility is to build a working product, not just generate an architecture document or UI prototype.
2. PRODUCT VISION
Technobren AI Vision is an international AI-powered CCTV monitoring SaaS platform.
A customer from any country, such as:

* United States
* United Arab Emirates
* India
* United Kingdom
* Uganda
* Other international markets

will visit our SaaS website and register their company.
The customer already has CCTV cameras installed at their physical office, factory, warehouse, construction site or industrial facility.
These cameras are connected to existing DVR/NVR recorders.
We do not want the customer to replace their existing CCTV infrastructure.
We want to connect the existing DVR/NVR system with Technobren AI Vision and provide:

1. Live CCTV monitoring.
2. AI-powered video analytics.
3. Real-time safety and security alerts.
4. Restricted-zone monitoring.
5. Object and person detection.
6. Snapshot capture.
7. Event-based video clips.
8. Optional cloud video recording.
9. Historical event analysis.
10. Reports and analytics.
11. Multi-site monitoring.
12. Remote monitoring from anywhere through a web dashboard.

The customer should be able to log in through our SaaS domain and manage their connected cameras without directly accessing their private DVR/NVR network from the browser.
3. MOST IMPORTANT TECHNICAL CHALLENGE
Understand this requirement carefully before writing any code.
3.1 Two different networks
Our cloud software and the customer's CCTV infrastructure will be on different networks.
Example:
Technobren Cloud – India or selected cloud region

* Domain: app.technobren.com
* Backend API
* PostgreSQL database
* Media Gateway
* AI Processing Engine
* Object Storage
* Notification Service

Customer Office – United States

* Office Router: 192.168.1.1
* DVR/NVR: 192.168.1.100
* Edge PC: 192.168.1.50
* CCTV Cameras connected to the DVR/NVR

These IP addresses are illustrative only.
The customer DVR/NVR is on a private network.
Our public cloud cannot normally access its private IP directly.
We must not design the system assuming that the cloud can directly open the customer's NVR IP.
3.2 Required solution: Technobren Edge Connector
We must develop our own software application named:
Technobren Edge Connector
It will be installed on an always-on Windows PC or mini-PC at the customer's physical location.
The Edge PC must have IP-level network reachability to the customer's DVR/NVR.
It can connect through:

* Ethernet LAN
* Office Wi-Fi
* A routed local network with appropriate firewall permissions

Being connected to the same Wi-Fi name is not sufficient. Actual network reachability must be verified.
The Edge Connector will:

1. Start automatically when the PC starts.
2. Identify its active network interfaces.
3. Discover supported DVR/NVR devices using ONVIF WS-Discovery where possible.
4. Provide manual recorder IP configuration as a fallback.
5. Authenticate using customer-provided DVR/NVR credentials.
6. Enumerate available recorder channels.
7. Identify channel stream profiles.
8. Retrieve or construct the model-specific RTSP stream URI.
9. Test selected camera streams.
10. Register selected channels with Technobren Cloud.
11. Forward authorized live video streams to cloud media ingest.
12. Maintain a secure outbound cloud control connection.
13. Send heartbeat and device health information.
14. Reconnect automatically after network interruptions.
15. Execute authorized cloud commands.
16. Report errors and diagnostics to the dashboard.

The Edge Connector must NOT assume every DVR/NVR is compatible.
Maintain a recorder compatibility system based on tested manufacturers, models and firmware versions.
3.3 DVR/NVR is the primary integration point
Our initial product scope is specifically:
Cameras connected to DVR/NVR recorders.
We are not building direct standalone Wi-Fi camera integration as the primary first-release workflow.
For DVR:

* Cameras may be analog.
* They may connect through coaxial cable.
* Edge does not read coaxial video directly.
* Edge reads the DVR's network-exposed channel streams.

For NVR:

* Cameras are usually IP cameras.
* They may connect through Ethernet or isolated PoE ports.
* Edge reads the NVR's channel streams through its reachable LAN interface.
* Some recorders isolate PoE camera ports, so this must be tested per model.

The platform must represent every selected recorder channel as a logical Technobren camera.
4. CORE SYSTEM ARCHITECTURE
Design the system around these components.
A. Customer-side Edge Connector
Responsibilities:

* Device pairing
* Recorder discovery
* Manual recorder setup
* ONVIF integration
* RTSP stream acquisition
* Vendor-specific adapters
* Channel mapping
* Video forwarding
* Heartbeat
* Connection recovery
* Secure credential storage
* Diagnostics
* Remote configuration
* Software updates

B. Cloud Backend
Responsibilities:

* Authentication
* Tenant management
* Company management
* Site management
* User management
* Role and permissions
* Edge device management
* Recorder management
* Camera channel management
* AI configuration
* Event management
* Evidence management
* Notification management
* Billing-ready architecture
* Audit logging

C. Media Gateway
Responsibilities:

* Receive video streams from Edge Connectors.
* Authenticate incoming stream publishers.
* Associate streams with tenant, site and camera IDs.
* Maintain live stream status.
* Distribute video to authorized browser clients.
* Provide stream health metrics.
* Support multiple viewers without opening unnecessary additional recorder sessions.

Evaluate MediaMTX or another suitable media server.
Do not finalize the media server without validating its actual ingest and playback capabilities.
D. AI Processing Engine
Responsibilities:

* Receive video from media ingest.
* Decode video frames.
* Sample frames at configurable FPS.
* Run AI inference.
* Track objects across frames.
* Apply zone and event rules.
* Validate events.
* Generate event metadata.
* Trigger evidence capture.
* Send event information to backend.

E. Evidence Storage
Responsibilities:

* Store snapshots.
* Store event clips.
* Support optional continuous cloud recording.
* Maintain retention policies.
* Provide secure evidence access.
* Support deletion and lifecycle management.

F. Frontend Dashboard
The customer must be able to manage the entire system through a browser.
5. REQUIRED ARCHITECTURE AND TECHNOLOGY
Use the following as the initial preferred stack. You may recommend changes when justified by a technical evaluation.
Backend

* Python
* FastAPI
* Pydantic
* SQLAlchemy
* Alembic
* PostgreSQL
* Redis where required
* WebSocket or MQTT-style control communication

Frontend

* Next.js
* React
* TypeScript
* Responsive UI
* Modern component architecture
* API integration
* WebRTC/HLS player according to selected media architecture

Edge Connector
Initial preferred implementation:

* Python
* FFmpeg or GStreamer
* ONVIF libraries
* RTSP stream reader
* Windows background service
* Linux daemon support in a later or parallel phase
* Secure configuration storage
* Automatic reconnect
* Structured logging

Evaluate packaging using suitable Windows service and installer technologies.
The Edge Setup UI and Edge Background Service should be separate logical components.
AI

* Python
* PyTorch
* ONNX Runtime where appropriate
* GPU acceleration when available
* Object detection
* Object tracking
* Rule engine
* Event validation

Do not select an AI model solely because it is popular.
Review model accuracy, commercial licensing, deployment requirements and hardware requirements.
Storage

* S3-compatible object storage
* PostgreSQL for metadata
* Object storage for snapshots and video clips

Infrastructure
Design deployment using:

* Docker
* Docker Compose for local development
* Environment-based configuration
* Reverse proxy
* HTTPS
* Production cloud deployment
* Centralized logging
* Monitoring
* Backup and recovery

Do not hardcode production credentials, domain names, ports or cloud secrets.
6. CONTROL PLANE AND MEDIA PLANE
This distinction is mandatory.
Do not treat all communication as one WebSocket connection.
Control Plane
Used for:

* Device pairing
* Heartbeats
* Edge status
* Configuration updates
* Camera enable/disable
* Stream start/stop commands
* Reconnect commands
* Acknowledgements
* Device revocation

Use an authenticated outbound TLS connection, such as WebSocket over TLS or an equivalent secure messaging mechanism.
Media Plane
Used for:

* Continuous video transfer from Edge to cloud media ingest.

Evaluate appropriate secure media protocols.
Possible candidates:

* SRT
* WebRTC-based ingest
* RTSP relay over a secure transport
* Other suitable media ingest architecture

Choose based on:

* Firewall compatibility
* NAT behaviour
* Latency
* Reliability
* Bandwidth
* Cloud scalability
* Implementation complexity

Do not assume a persistent WebSocket is automatically the correct transport for all video streams.
Playback Plane
Used for:

* Cloud to customer browser live video.

Evaluate:

* WebRTC
* HLS
* Low-latency HLS where required

The browser must receive video from our cloud media service, not directly from the customer's private NVR IP.
Document the final selected architecture and its required network connectivity.
7. CUSTOMER ONBOARDING WORKFLOW
Build the following complete customer journey.
Step 1: Registration
Customer opens:
https://app.technobren.com
Customer registers:

* Company name
* Email
* Password
* Country
* Contact information

Step 2: Company Setup
Customer creates a company profile.
Step 3: Site Setup
Customer creates one or more physical sites.
Example:
ABC Manufacturing

* New York Factory
* New Jersey Warehouse
* Texas Office

Step 4: Edge Connector Setup
Customer opens the Edge Connector section.
Dashboard generates a short-lived, single-use pairing code.
Customer downloads the official signed Edge installer.
Step 5: Installation
Customer IT installs Edge Connector on an always-on PC/mini-PC.
The Edge PC must be on a network that can reach the DVR/NVR.
Step 6: Pairing
Edge Connector sends pairing code to cloud over TLS.
Cloud validates code and binds the device to the correct tenant and site.
Cloud issues a unique revocable Edge device identity.
Step 7: Recorder Discovery
Edge attempts ONVIF discovery.
If discovery fails, customer can manually enter:

* Recorder name
* Manufacturer
* Model
* Local IP
* Required service port
* Username
* Password

Step 8: Recorder Authentication
Edge tests reachability and credentials.
Never store passwords in plain text.
Step 9: Channel Discovery
Retrieve available channels and supported profiles.
Show channel information in the dashboard.
Step 10: Camera Selection
Customer selects channels to connect.
Example:

* Channel 1 – Factory Gate
* Channel 2 – Warehouse
* Channel 3 – Production
* Channel 4 – Parking

Step 11: Stream Testing
Test RTSP access for each selected channel.
Show clear status:

* Connected
* Authentication Failed
* Stream Unavailable
* Unsupported Recorder
* Network Unreachable
* Streaming

Step 12: Cloud Registration
Register selected channels with stable Technobren camera IDs.
Step 13: Live Streaming
Start forwarding selected streams to the cloud media gateway.
Step 14: AI Configuration
Customer selects AI modules and configures zones/rules.
Step 15: Monitoring
Customer views live video, events, snapshots, clips and reports.
Implement this workflow as a usable product, not just static screens.
8. EDGE CONNECTOR – DETAILED FUNCTIONAL REQUIREMENTS
Build this as an independent application/service.
Edge Setup Application
Must support:

* Pairing
* Recorder discovery
* Manual recorder entry
* Credential entry
* Connection testing
* Channel listing
* Channel selection
* Stream profile selection
* Start/stop forwarding
* Diagnostics
* Logs
* Service status

Edge Background Service
Must support:

* Automatic startup
* Cloud authentication
* Recorder connections
* RTSP session management
* Video forwarding
* Heartbeats
* Configuration synchronization
* Reconnection
* Command handling
* Stream health reporting
* Graceful shutdown
* Secure updates

Discovery
Use ONVIF WS-Discovery where supported.
Important:
ONVIF discovery may fail when:

* Multicast is blocked.
* Recorder and Edge are in different VLANs.
* Firewall blocks discovery.
* Device does not expose ONVIF.
* Recorder configuration disables the service.

Therefore manual IP configuration is mandatory.
RTSP
Do not hardcode one generic RTSP URL for every recorder.
Implement:

* Recorder-specific adapters
* Model-specific URL generation or retrieval
* Authentication testing
* Main stream and sub-stream selection
* Reconnection
* Stream health checks

Use FFmpeg or GStreamer where suitable.
Never log credential-bearing RTSP URLs.
Recorder Compatibility
Create a compatibility registry.
Suggested fields:

* Manufacturer
* Model
* Firmware version
* ONVIF support
* RTSP support
* Channel enumeration support
* Main/sub-stream support
* Tested status
* Known limitations
* Test date

Only mark a model as supported after actual validation.
9. DASHBOARD MODULES
Build a professional enterprise dashboard.
9.1 Overview Dashboard
Show:

* Total companies/sites as applicable to platform administration
* Total recorders
* Total cameras
* Online cameras
* Offline cameras
* Active Edge devices
* Active AI modules
* Total events
* Critical alerts
* Recent events
* System health

Customer users must only see their authorized tenant data.
9.2 Company Management

* Company profile
* Company settings
* Subscription-ready structure
* Sites
* Users
* Activity logs

9.3 Site Management

* Create site
* Edit site
* Delete site with safeguards
* Site address and timezone
* Associated Edge devices
* Associated recorders
* Associated cameras

9.4 Edge Management

* Pair Edge device
* View device status
* View version
* Last heartbeat
* Network diagnostics
* Revoke device
* Update device
* Restart service through authorized command
* View logs

9.5 Recorder Management

* Add recorder
* Auto discover
* Manual add
* Edit recorder
* Test credentials
* Test connection
* Sync channels
* View recorder status
* Remove recorder

9.6 Camera Management

* Camera list
* Channel number
* Camera name
* Recorder
* Site
* Online/offline status
* Stream status
* Main/sub-stream selection
* Enable/disable platform forwarding
* Enable/disable AI
* Reconnect
* Remove camera

9.7 Live Monitoring
Build:

* Camera grid
* Single camera view
* Fullscreen
* Live status
* Camera search
* Site filter
* Camera group
* Responsive layout

Use a proper browser video player for the selected streaming protocol.
9.8 AI Analytics
Show:

* Available AI modules
* Enabled modules
* Camera assignment
* AI processing status
* Detection configuration
* Zone configuration
* Confidence threshold
* Schedule
* Event cooldown

9.9 Events and Alerts
Show:

* Event ID
* Camera
* Site
* Event type
* Severity
* Timestamp
* Snapshot
* Clip
* Status
* Acknowledge
* Resolve
* Export where authorized

9.10 Evidence Management

* Snapshot gallery
* Event clips
* Search and filters
* Retention
* Secure preview
* Authorized download
* Audit trail

9.11 User Management
Implement tenant/site-level permissions.
Suggested roles:

* Company Admin
* Site Manager
* Security Operator
* Viewer

Never rely on frontend-only authorization.
10. AI VISION ENGINE
Build AI processing as a separate service from the main API backend.
The AI engine should consume selected video streams from the media pipeline.
Processing flow

1. Receive stream.
2. Decode frames.
3. Sample frames at configured FPS.
4. Run inference.
5. Track detections.
6. Apply AI rules.
7. Validate event.
8. Generate event.
9. Capture evidence.
10. Send event to backend.
11. Trigger notifications.

Initial AI module architecture
Create a modular AI registry so new models can be added without rewriting the whole system.
Potential modules:

1. Person Detection
2. Helmet Detection
3. Safety Vest Detection
4. Restricted Zone Intrusion
5. Fire and Smoke Detection
6. Vehicle Detection
7. PPE Compliance
8. Crowd Detection
9. Loitering Detection
10. Fall Detection

Do not pretend all these models are already implemented.
For the first working release, implement one carefully selected AI module and create a clean extension architecture for the remaining modules.
AI Configuration
Support:

* Confidence threshold
* Frame sampling rate
* Zone coordinates
* Detection schedules
* Minimum event duration
* Multiple-frame confirmation
* Cooldown
* Event severity

Event Generation
Example:
Camera: Production Area
Module: Helmet Detection
Person detected
Helmet not detected
Condition confirmed
Event generated
Snapshot captured
Notification sent
Avoid generating alerts from a single uncertain frame unless the configured rule explicitly permits it.
11. SNAPSHOT, CLIP AND RECORDING ARCHITECTURE
Treat these as separate capabilities.
Existing NVR Recording
The customer's recorder may continue recording locally.
Our platform must not assume it controls the recorder's recording schedule.
Snapshot Capture
Capture a frame:

* When an AI event occurs
* On an authorized manual request

Store:

* Tenant ID
* Site ID
* Camera ID
* Event ID
* Timestamp
* Object storage reference

Event Video Clips
Support configurable pre-event and post-event duration.
Use a rolling buffer or segmented recording mechanism.
Continuous Cloud Recording
Make this an optional feature.
It requires:

* Storage estimation
* Retention configuration
* Bandwidth estimation
* Customer consent
* Pricing and usage limits
* Deletion/lifecycle policies

Do not enable continuous cloud recording for every customer by default.
12. DATABASE DESIGN
Design a proper normalized PostgreSQL schema.
At minimum consider:

* tenants
* companies
* sites
* users
* roles
* permissions
* edge_devices
* edge_pairing_tokens
* recorders
* recorder_credentials (secure secret references, not plaintext)
* recorder_compatibility
* camera_channels
* streams
* stream_sessions
* ai_modules
* ai_configurations
* ai_zones
* events
* event_evidence
* snapshots
* video_clips
* notifications
* audit_logs
* subscriptions
* usage_metrics

Requirements:

* Proper foreign keys
* Indexes
* Unique constraints
* Timestamps
* Soft-delete strategy where appropriate
* Tenant isolation
* Migration support
* Auditability

Every recorder, channel, stream, event and evidence object must be associated with the correct tenant/site.
Enforce authorization at the backend/database layer.
13. SECURITY REQUIREMENTS
Security is a first-class requirement.
Implement:

* HTTPS/TLS
* Secure password hashing
* JWT/session security
* Refresh token strategy
* Unique Edge device credentials
* Short-lived pairing tokens
* Device revocation
* Encrypted recorder credentials
* Secret redaction in logs
* Role-based access control
* Tenant isolation
* Secure media access
* Short-lived playback authorization
* Audit logs
* Rate limiting
* Input validation
* Secure file access
* Signed Edge installers
* Signed updates
* Backup and recovery

Do not expose the customer's DVR/NVR directly to the public internet as the default solution.
Do not require unnecessary router port forwarding.
Do not store secrets in frontend code or source control.
Do not invent compliance certifications.
International video processing requires customer consent, retention policies, data residency decisions and legal/privacy review.
14. NETWORK AND BANDWIDTH ENGINEERING
Build diagnostics for:

* Edge-to-recorder reachability
* ONVIF discovery
* RTSP connectivity
* Cloud connectivity
* Upload bandwidth
* Packet loss
* Stream bitrate
* Frame rate
* Latency
* Stream interruptions

Example bandwidth calculations:
50 cameras × 2 Mbps = approximately 100 Mbps upstream.
50 cameras × 512 Kbps = approximately 25.6 Mbps upstream.
These are examples only.
Actual bandwidth must be measured from the selected recorder stream profiles.
Implement configurable:

* Main stream
* Sub-stream
* Bitrate
* Frame rate
* AI sampling FPS
* Camera forwarding enable/disable

Do not start every available channel automatically.
The customer must explicitly select and authorize channels.
15. FAILURE HANDLING AND RELIABILITY
The platform must correctly handle:

* Edge PC shutdown
* Customer internet outage
* Router restart
* Recorder restart
* RTSP failure
* Authentication failure
* Cloud media gateway failure
* AI worker failure
* Storage failure
* Network latency
* Packet loss

Implement:

* Heartbeats
* Stream health
* Reconnect with exponential backoff and jitter
* Timeouts
* Retry limits
* Clear error states
* Structured logs
* Diagnostics
* Safe service restart
* Signed updates
* Rollback

When the customer internet is down, cloud live streaming and cloud AI processing cannot continue. The NVR may continue its own local recording. Do not falsely show cameras as online when the stream is unavailable.
16. MULTI-TENANT SAAS ARCHITECTURE
This is a commercial SaaS product.
Multiple companies must use the same platform without seeing each other's data.
Example:
Tenant A: ABC Manufacturing
Tenant B: XYZ Construction
Tenant C: Global Warehouse Group
Each tenant has:

* Its own sites
* Its own Edge devices
* Its own recorders
* Its own camera channels
* Its own AI configurations
* Its own events
* Its own evidence
* Its own users

Enforce tenant ownership in every API, query and media authorization path.
Test that one tenant cannot access another tenant's cameras, streams, snapshots, clips or reports.
17. DEVELOPMENT PHASES
Do not attempt to build everything in one uncontrolled implementation.
Develop in phases.
PHASE 0 – PROJECT AUDIT AND TECHNICAL PLAN
Before coding:

1. Inspect the complete existing repository.
2. Identify existing applications and technologies.
3. Identify current folder structure.
4. Identify reusable code.
5. Identify missing modules.
6. Check environment and dependencies.
7. Prepare architecture.
8. Prepare development roadmap.
9. Prepare database ER diagram.
10. Prepare API endpoint plan.
11. Prepare Edge-to-cloud communication plan.
12. Prepare media architecture decision.
13. Prepare testing strategy.
14. Identify technical risks and unresolved decisions.

Do not delete or overwrite existing working code.
If the repository is empty, initialize the project structure.
PHASE 1 – FOUNDATION
Implement:

* Repository structure
* Backend setup
* Frontend setup
* PostgreSQL integration
* Environment configuration
* Docker Compose
* Logging
* Health endpoints
* Database migrations
* Authentication foundation

PHASE 2 – TENANT AND SITE MANAGEMENT
Implement:

* Registration
* Login
* Company
* Tenant
* Site
* User
* Permissions

Test tenant isolation.
PHASE 3 – EDGE CONNECTOR MVP
Implement:

* Edge application
* Background service
* Pairing
* Device identity
* ONVIF discovery
* Manual recorder setup
* Authentication
* Channel enumeration
* RTSP testing
* Health reporting

PHASE 4 – LIVE VIDEO PIPELINE
Implement:

* Media gateway
* Edge media forwarding
* Stream registration
* Stream status
* Browser playback
* Reconnection
* Remote access test

This phase is a critical milestone.
PHASE 5 – CAMERA AND RECORDER DASHBOARD
Implement:

* Recorder management
* Camera channel management
* Channel selection
* Enable/disable forwarding
* Connection diagnostics
* Live monitoring

PHASE 6 – AI ENGINE
Implement:

* Video ingestion
* Frame extraction
* Model inference
* Tracking
* Rules
* One initial AI module
* Event generation

PHASE 7 – EVIDENCE AND NOTIFICATIONS
Implement:

* Snapshot capture
* Event clips
* Storage
* Notification service
* Event dashboard
* Reports

PHASE 8 – SECURITY AND RELIABILITY
Implement:

* Device revocation
* Credential protection
* Tenant isolation tests
* Network failure tests
* Service recovery
* Monitoring
* Audit logs
* Backup

PHASE 9 – RECORDER COMPATIBILITY AND SCALABILITY
Expand tested recorder models.
Test:

* Multiple channels
* Multiple recorders
* Multiple Edge devices
* Higher video bitrate
* Concurrent browser viewers
* AI throughput
* Cloud storage usage

18. REQUIRED PROJECT STRUCTURE
Propose and implement a maintainable monorepo or clearly separated repositories.
Suggested logical structure:
technobren-ai-vision/

```
backend/
    app/
        api/
        core/
        models/
        schemas/
        services/
        repositories/
        security/
        workers/
    migrations/
    tests/
    requirements.txt

frontend/
    src/
        app/
        components/
        features/
        hooks/
        services/
        types/
        lib/

edge-connector/
    app/
        discovery/
        recorders/
        onvif/
        rtsp/
        media/
        cloud/
        pairing/
        commands/
        health/
        security/
        diagnostics/
    installer/
    tests/

media/
    config/
    deployment/
    tests/

ai-engine/
    app/
        ingestion/
        decoding/
        inference/
        tracking/
        rules/
        events/
        modules/
    models/
    tests/

infrastructure/
    docker/
    nginx/
    monitoring/
    scripts/

docs/
    architecture/
    networking/
    api/
    database/
    edge/
    ai/
    deployment/
    testing/

docker-compose.yml
.env.example
README.md
```

You may improve this structure if a better architecture is justified.
Keep services modular and avoid creating one giant file.
19. REQUIRED DOCUMENTATION
Maintain these documents throughout development:

1. README.md
2. PROJECT_OVERVIEW.md
3. SYSTEM_ARCHITECTURE.md
4. NETWORKING_ARCHITECTURE.md
5. EDGE_CONNECTOR_DESIGN.md
6. RECORDER_COMPATIBILITY.md
7. MEDIA_STREAMING_DESIGN.md
8. AI_PROCESSING_DESIGN.md
9. DATABASE_SCHEMA.md
10. API_DOCUMENTATION.md
11. SECURITY_DESIGN.md
12. DEVELOPMENT_ROADMAP.md
13. TESTING_STRATEGY.md
14. DEPLOYMENT_GUIDE.md
15. TROUBLESHOOTING.md
16. CHANGELOG.md

Keep documentation consistent with actual implementation.
Do not document features as completed when they are only planned.
20. TESTING AND ACCEPTANCE CRITERIA
The first complete proof of concept must demonstrate:

1. One real supported DVR/NVR.
2. Two connected recorder channels.
3. One always-on Edge PC.
4. Edge pairing with the correct cloud tenant/site.
5. Recorder discovery or successful manual setup.
6. Successful recorder authentication.
7. Successful channel enumeration.
8. RTSP stream acquisition.
9. Secure video forwarding to cloud.
10. Cloud media ingest.
11. Browser playback from a separate network.
12. One working AI detection module.
13. Event generation.
14. Snapshot capture.
15. Event clip generation if implemented in the PoC.
16. Dashboard notification.
17. Internet interruption and automatic recovery.
18. Tenant isolation test.
19. Edge credential revocation test.
20. Clear offline status when the customer network is unavailable.

Do not mark the PoC complete until these tests have actual results.
21. DEVELOPMENT RULES
Follow these rules throughout the project.

1. Do not generate the entire project as one huge code dump.
2. Do not create fake functionality or placeholder success messages.
3. Do not mark a feature completed without implementing and testing it.
4. Do not assume all DVR/NVR models are compatible.
5. Do not hardcode RTSP URLs for every manufacturer.
6. Do not expose recorder credentials in logs.
7. Do not expose NVR ports publicly as the default architecture.
8. Do not mix frontend, backend, Edge and AI responsibilities.
9. Do not bypass authentication or tenant permissions.
10. Do not overwrite existing project files without inspecting them.
11. Use proper environment variables.
12. Use database migrations.
13. Add unit and integration tests.
14. Run linting and type checks where applicable.
15. Fix errors before moving to dependent tasks.
16. Keep code modular and production-oriented.
17. Add meaningful comments for complex networking and media logic.
18. Record important architecture decisions.
19. Update documentation after each phase.
20. Maintain a list of known limitations.

If an important design decision is uncertain, document alternatives and recommend one based on evidence.
Do not silently invent ports, protocols, recorder capabilities or cloud requirements.
22. HOW YOU MUST START WORK
Follow this exact execution approach.
FIRST RESPONSE: PROJECT UNDERSTANDING AND AUDIT
Start by:

1. Inspecting the repository and development environment.
2. Understanding existing files and code.
3. Summarizing the product requirements.
4. Creating the system architecture.
5. Creating the initial folder structure proposal.
6. Creating the database ERD.
7. Creating the Edge-to-cloud networking flow.
8. Creating the media streaming design.
9. Creating the AI processing flow.
10. Creating the implementation backlog with dependencies.
11. Identifying all technical unknowns.
12. Identifying the first recorder/Edge hardware needed for the PoC.

Create the planning documents in the project repository.
THEN START IMPLEMENTATION
Do not stop after producing a plan.
Once the audit and initial architecture are documented:

* Begin Phase 1.
* Create actual files.
* Configure the backend.
* Configure the frontend.
* Configure PostgreSQL.
* Set up Docker Compose.
* Implement health checks.
* Implement database migrations.
* Run the application.
* Test it.
* Fix any errors.

Then continue phase by phase.
For any feature that requires physical DVR/NVR hardware, real recorder credentials, cloud credentials or network access that you do not have:

* Build the interface and integration abstraction.
* Create a mock/test adapter where appropriate.
* Clearly label the feature as awaiting hardware validation.
* Never claim real recorder compatibility without testing.

Ask me only for essential information that cannot be safely inferred, such as actual repository access, hardware model, cloud credentials or required business decisions.
Never ask me to provide passwords or secrets directly in chat. Use secure environment configuration.
Before destructive actions, database resets, deleting existing files or changing production resources, request explicit approval.
23. REQUIRED DEVELOPMENT REPORT
After every development phase, provide a concise report containing:
Phase:
Implemented:
Files Created:
Files Modified:
Database Changes:
APIs Created:
Tests Executed:
Test Results:
Current Working Features:
Known Issues:
Hardware/Cloud Requirements:
Next Development Phase:
Maintain a project status file named:
PROJECT_STATUS.md
Update it whenever implementation progress changes.
24. FINAL PRODUCT GOAL
The final product should work like this:
CUSTOMER – ANY COUNTRY
Existing CCTV Cameras
|
v
Customer DVR/NVR
|
| Local RTSP / Supported API
v
TECHNOBREN EDGE CONNECTOR
|
| Secure Outbound Video + Control
v
TECHNOBREN CLOUD
|
+---- Media Gateway
|
+---- AI Processing Engine
|
+---- Event Engine
|
+---- Evidence Storage
|
+---- Notification Service
|
v
CUSTOMER DASHBOARD
app.technobren.com
The customer can log in from anywhere and access authorized:

* Live CCTV streams
* AI monitoring
* Detection events
* Warnings
* Snapshots
* Event clips
* Recordings where enabled
* Reports
* Multiple sites
* Camera configuration

The system must be secure, scalable, modular and maintainable.
FINAL INSTRUCTION
Start by understanding the complete project.
Audit the repository.
Create the architecture and development plan.
Then begin actual implementation phase by phase.
Do not just explain how Technobren AI Vision can be built. Start building it.
Your ultimate objective is a working, tested, production-oriented Technobren AI Vision SaaS platform.
</pasted_content id="c02f">

<pasted_content id="c02f">
CRITICAL REQUIREMENT: MULTI-CLIENT MULTI-TENANT SAAS ARCHITECTURE
Technobren AI Vision is not a single-company CCTV monitoring application.
Technobren is a SaaS service provider that will provide AI Vision services to multiple independent customer companies across different countries.
The platform must be designed from day one to support 10, 100, 1,000 or more customer companies without creating separate software installations for every customer.
1. Multiple Independent Customers
Example:
Technobren AI Vision SaaS Platform
Tenant 1: ABC Manufacturing – USA
Tenant 2: XYZ Construction – UAE
Tenant 3: Global Warehouse – India
Tenant 4: Smart Industries – UK
Tenant 5: Secure Logistics – Uganda
Each company must have its own independent environment within the shared SaaS platform.
2. Every Customer Must Have Separate Resources
Every tenant must independently manage:

* Company profile
* Company administrator
* Users and permissions
* Subscription and billing information
* Multiple physical sites
* Multiple Edge Connector devices
* Multiple DVR/NVR recorders
* Multiple camera channels
* Camera names and groups
* AI modules and configurations
* Detection zones
* Live monitoring
* Events and alerts
* Snapshots
* Event clips
* Cloud recordings
* Reports
* Audit logs
* Storage and retention settings

Example:
ABC Manufacturing – USA

* New York Factory
   * Edge Connector 1
   * NVR 1
      * Camera 1
      * Camera 2
      * Camera 3
   * NVR 2
      * Camera 4
      * Camera 5
* New Jersey Warehouse
   * Edge Connector 2
   * DVR 1
      * Camera 1
      * Camera 2

XYZ Construction – UAE

* Dubai Construction Site
   * Edge Connector 1
   * NVR 1
      * Camera 1
      * Camera 2
* Abu Dhabi Site
   * Edge Connector 2
   * NVR 2
      * Camera 1
      * Camera 2

These customer environments must remain completely separate.
3. Strict Tenant Data Isolation
This is one of the highest-priority architectural requirements.
ABC Manufacturing must never be able to access:

* XYZ Construction's cameras
* XYZ Construction's live streams
* XYZ Construction's Edge devices
* XYZ Construction's snapshots
* XYZ Construction's recordings
* XYZ Construction's events
* XYZ Construction's users
* XYZ Construction's reports

The same restriction applies to every tenant.
Implement tenant-level authorization and data isolation at the backend and database layers.
Do not depend only on frontend filtering.
Evaluate PostgreSQL Row-Level Security where appropriate.
Every relevant database record must have correct tenant and site ownership.
Test cross-tenant access explicitly.
4. Edge Connector Multi-Tenant Binding
Every Edge Connector must be uniquely registered and bound to:

* One tenant
* One site
* One device identity

An Edge device belonging to ABC Manufacturing must never be able to register its streams under XYZ Construction.
Use:

* Unique device identity
* One-time pairing token
* Short-lived pairing codes
* Device authentication
* Revocable credentials
* Server-side tenant validation
* Audit logs

One company may have multiple Edge Connector installations at different sites.
One site may have multiple recorders.
One recorder may have multiple camera channels.
Support these relationships properly.
5. Shared Cloud Infrastructure
Use a shared, scalable cloud infrastructure to serve all customers.
Do not create a completely separate backend deployment for every new customer unless a dedicated deployment is required by an enterprise contract.
The architecture should support:

* Shared SaaS backend
* Shared authentication service
* Shared database with strict tenant isolation
* Shared media infrastructure
* Tenant-aware AI processing
* Tenant-aware evidence storage
* Shared notification infrastructure
* Tenant-specific configurations and limits

The system must identify every incoming Edge device and media stream using authenticated device identity and server-validated tenant/site/camera mapping.
Never trust a tenant ID supplied only by the Edge client or browser.
6. Tenant-Aware Video Streaming
Every incoming camera stream must be associated with:

* Tenant ID
* Site ID
* Edge Device ID
* Recorder ID
* Camera Channel ID
* Stream ID

The media gateway must validate the authenticated publisher and its permitted stream mappings.
A customer must only be able to watch their authorized camera streams.
Implement short-lived playback authorization and secure stream access.
Do not expose predictable public stream URLs that allow one customer to view another customer's cameras.
7. Tenant-Aware AI Processing
AI processing must preserve customer ownership throughout the pipeline.
Example:
ABC Manufacturing
Camera 1
Helmet Detection
Event A
Snapshot A
XYZ Construction
Camera 1
Restricted Zone Detection
Event B
Snapshot B
Events and evidence must always retain the correct tenant, site and camera associations.
A tenant must only receive alerts and reports for its own resources.
8. Tenant Resource and Usage Management
Design the platform to track usage independently for each customer.
Track:

* Number of sites
* Number of Edge devices
* Number of recorders
* Number of connected cameras
* Number of active streams
* AI processing usage
* Cloud recording usage
* Snapshot and clip storage
* Bandwidth consumption
* User count

Create a subscription-ready architecture.
Example subscription limits:
Starter:

* 1 site
* 1 Edge device
* 5 cameras
* Selected AI modules

Business:

* Multiple sites
* Multiple Edge devices
* 25 cameras
* Multiple AI modules

Enterprise:

* Custom site and camera limits
* Advanced retention
* Custom AI configurations
* Dedicated support options

These are illustrative plans. Keep limits configurable instead of hardcoding them.
Support subscription status, usage limits, plan upgrades and over-limit behaviour.
Do not unexpectedly disconnect customer cameras because of an application-level billing error. Define and document graceful enforcement policies.
9. Platform Super Admin
Technobren must have a separate Super Admin panel.
Super Admin can:

* View all registered tenants
* Activate or suspend tenants
* Manage subscriptions
* View total platform usage
* View Edge device health
* View recorder compatibility
* Monitor cloud services
* Manage AI module availability
* Manage global system configuration
* View platform-level audit logs
* Manage support operations

Super Admin access must not mean unrestricted access to private customer video.
Video access for support must be separately authorized, audited and controlled.
10. Scalability and Isolation Testing
The architecture must not be limited to 10 customers.
Design for horizontal scaling of:

* Backend API instances
* Media gateway instances
* AI workers
* Notification workers
* Background jobs
* Storage services

Support multiple cloud regions as a future capability.
Create load and isolation tests for:

* 10 tenants
* 100 tenants
* 1,000 tenants
* Multiple sites per tenant
* Multiple Edge devices per site
* Multiple recorders per site
* Hundreds or thousands of active camera streams

Do not claim a particular scale is supported until load testing proves it.
11. Required Multi-Tenant Architecture Documentation
Create:

* MULTI_TENANT_ARCHITECTURE.md
* TENANT_ISOLATION_DESIGN.md
* SUBSCRIPTION_AND_USAGE_DESIGN.md
* SUPER_ADMIN_DESIGN.md
* MULTI_TENANT_TEST_PLAN.md

Include ER diagrams, data relationships, API authorization rules, media stream ownership and isolation test cases.
FINAL REQUIREMENT
Technobren AI Vision must operate as one central SaaS platform serving multiple independent customer companies.
Every customer must have its own logically isolated environment, while Technobren manages the shared cloud platform centrally.
Build the architecture so that adding a new customer is primarily an onboarding and configuration operation, not a requirement to create an entirely new application or backend deployment.
</pasted_content id="c02f">
