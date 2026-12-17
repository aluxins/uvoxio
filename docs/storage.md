# Data Storage

Uvoxio separates data according to its purpose and lifetime. The basic model uses static configuration, persistent device settings, and dynamic runtime parameters.

## Config — Static Configuration

Contains service operating parameters defined by the developer. It is used to configure component behavior and is not intended to be modified by the user during operation.

## SecureConfig — Persistent Settings

`SecureConfig` stores user settings in Flash. Settings can be changed while the device is running and are preserved across reboots.

The project README lists the following implementation mechanisms:

- AES-CBC data encryption;
- HMAC-SHA256 integrity verification;
- configuration recovery after an interrupted write;
- distribution of write cycles across file slots (wear leveling);
- configuration rollback protection;
- RAM caching.

These items describe the stated implementation mechanisms. Their presence does not replace a separate assessment of the cryptographic scheme, key management, and threat model.

## ParameterBuffer — Dynamic Parameters

`ParameterBuffer` is the runtime buffer for current device parameters. Data is stored in RAM and used during operation without requiring continuous writes to Flash.

Examples:
- RFID card UID;
- current IP address;
- distance to an object detected by the radar;
- radar firmware version;
- device security state.

## EventQueue — Events

The event bus provides message exchange between services and the application coordinator. It does not replace settings storage or runtime parameters; its purpose is event delivery.

## Summary

| Component       | Data location             | Purpose                     |
|-----------------|---------------------------|-----------------------------|
| Config          | Application configuration | Static operating parameters |
| SecureConfig    | Flash, with RAM caching   | Persistent user settings    |
| ParameterBuffer | RAM                       | Current device state        |
| EventQueue      | Event queue               | Asynchronous communication  |

Related documentation: [System Components](configuration.md), [MQTT and Message Queues](services/mqtt.md).
