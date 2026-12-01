# Smart BMS Monitoring System

## About the Project

The Smart BMS Monitoring System is a battery monitoring platform designed with Electric Vehicle (EV) applications in mind. The project focuses on monitoring important battery parameters and identifying abnormal operating conditions that could affect battery performance and safety.

It combines embedded systems, sensor-based monitoring, and software technologies to provide a better understanding of battery health and operating conditions.

## Project Objectives

- Monitor important battery parameters.
- Identify abnormal battery operating conditions.
- Improve battery safety through early fault detection.
- Provide a structured approach to battery monitoring.
- Explore the integration of embedded systems and software for EV applications.

## Live Demo

Experience the working simulation of the EV Battery Fire Early-Warning System through Wokwi.

**[▶ Run Live Simulation on Wokwi](https://wokwi.com/projects/481137746697257985)**

The simulation demonstrates:

- Battery temperature monitoring.
- Gas and smoke detection.
- Voltage and current monitoring.
- SAFE, WARNING, and CRITICAL condition detection.
- LED and buzzer-based alerts.
- Simulated relay-based battery cut-off.

**[View Project Source Code on GitHub](https://github.com/meghkademani/Smart-BMS-Monitoring-System)**

## System Architecture

The overall system follows a structured monitoring architecture:

**1. Battery Data / Input Layer**
- Collects battery-related parameters.
- Monitors voltage, current, temperature, and gas levels.

**2. Backend Processing**
- Processes incoming sensor readings.
- Evaluates parameter values against predefined thresholds.
- Identifies abnormal operating conditions.

**3. Data Handling**
- Organizes and manages the collected information.
- Supports monitoring and further analysis.

**4. Frontend Interface**
- Provides an interface for accessing monitoring information.
- Displays relevant battery parameters and system status.

**5. Monitoring Dashboard**
- Presents battery monitoring information.
- Helps users understand the system's operating condition.

## Project Structure

The project is organized into two main sections:

- **Frontend:** Handles the user interface and presentation of monitoring information.
- **Backend:** Manages processing and handling of battery-related data.

## Technologies Used

| Technology | Purpose |
|---|---|
| ESP32 | Main embedded controller |
| DS18B20 | Temperature monitoring |
| MQ-2 | Gas and smoke detection |
| Potentiometers | Simulated voltage and current inputs |
| SSD1306 OLED | Displays battery parameters |
| LEDs | Visual status indication |
| Buzzer | Audio warning |
| Relay | Simulated battery cut-off control |
| Arduino C++ | Embedded programming |
| Wokwi | Circuit simulation and testing |
| HTML, CSS, JavaScript | Frontend development |
| Backend technologies | Data processing and handling |

## Applications

- Electric Vehicle battery monitoring.
- Battery safety and protection systems.
- Early identification of abnormal battery conditions.
- Embedded battery management applications.
- EV battery research and development.

## Future Scope

- Integration of real-time battery voltage and current sensors.
- Improved State of Charge (SoC) and State of Health (SoH) estimation.
- IoT-based remote battery monitoring.
- Advanced fault detection and alert mechanisms.
- Integration with practical EV battery systems.
- Battery performance analysis and visualization.

## Learning Outcomes

Through this project, I explored the integration of embedded systems, sensor-based monitoring, software development, and battery safety concepts.

It also helped me understand how hardware and software can work together to develop practical
