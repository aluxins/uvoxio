# MQTT Service

The MQTT service contains the asynchronous `MQTTAsync` client and an outgoing-message queue system with two priorities: `priority` and `normal`.

The queues use a two-level storage model: messages are stored in RAM first and can be moved to Flash when the buffer is full.

## Subsystem Structure

```text
                MQTTService
                     |
                 MQTTAsync
                     |
                 MQTTQueue
                 /        \
           priority      normal
               |            |
         PersistentQueue  PersistentQueue
               |            |
          MQTTQueueRAM  MQTTQueueRAM
               |            |
          FlashJournal  FlashJournal
               |            |
             Flash        Flash
```

## Component Responsibilities

- **MQTTQueue** — manages message priorities.
- **PersistentQueue** — manages two-level storage.
- **MQTTQueueRAM** — stores messages in volatile memory.
- **FlashJournal** — stores messages in Flash.

## FlashJournal

The Flash queue is organized as a set of segments. Each segment contains a header and a sequence of records.

The queue operates in circular mode: when available space is exhausted, older messages may be removed to make room for new ones.

This separation keeps priority handling, RAM-buffer management, and persistent storage independent.
