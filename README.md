# MaintainIQ – Smart Maintenance Operations & Technician Assignment System

## Project Overview
MaintainIQ is a database-driven maintenance management system designed to streamline facility maintenance operations, service requests, technician assignments, and work progress tracking.

This project was developed as part of the BIS 698 course at Central Michigan University.

## Business Problem
Traditional maintenance processes can lead to inefficient technician allocation, delayed service requests, manual tracking, and limited operational visibility.

MaintainIQ addresses these challenges through a centralized maintenance management platform.

## Key Features
- Role-based user authentication
- Maintenance service request management
- Automated priority scoring
- Skill-based technician recommendations
- Technician workload and availability tracking
- Assignment approval and status tracking
- Maintenance cost tracking
- Work logs and material usage
- User feedback management
- Administrative dashboards

## Technologies Used
- Python
- Streamlit
- MySQL
- MySQL Workbench
- Pandas
- Visual Studio Code

## Business Analysis and System Design
- Business requirements analysis
- Business process modeling
- Data Flow Diagrams (DFD)
- Entity Relationship Diagram (ERD)
- Relational database design
- Workflow automation
- Decision support
- System testing and documentation

## Database Design
The relational database includes 17 interconnected tables and 783 demonstration records, supporting maintenance workflows, technician recommendations, resource management, and operational reporting.

## System Roles
- Requester
- Service Center Staff
- Shop Supervisor
- Technician
- Administrator

## Business Value
- Improved operational visibility
- More informed technician allocation
- Streamlined maintenance workflows
- Centralized information management
- Data-driven decision support

## Installation

1. Install Python and MySQL.
2. Download or clone this repository.
3. Install dependencies:

   pip install -r requirements.txt

4. Import database.sql into an empty local MySQL database.
5. Configure local MySQL connection settings in db.py.
6. Create a local user using:

   python create_user.py

7. Launch the application:

   python launch.py

## Data Privacy
This portfolio version contains anonymized demonstration data. Original database credentials and user password hashes have been removed.

## Project Status
Academic prototype. The sanitized local database configuration requires further integration testing.

## Academic Project
Central Michigan University
Master of Science in Information Systems
BIS 698 | Fall 2026


## Application Screenshots

### Maintenance Dashboard
![Maintenance Dashboard](dashboard.png)

### Smart Technician Recommendation
![Technician Recommendation](technician-recommendation.png)

### Technician Assignment
![Technician Assignment](technician-assignment.png)

### Technician Work Management
![Assigned Work](assigned-work.png)

### Maintenance Work History
![Work History](work-history.png)

### Facilities Management
![Facilities Management](facilities-management.png)

### User and Role Management
![User Management](user-creation.png)

### Cost Tracking and Feedback
![Cost and Feedback](cost-and-feedback.png)
