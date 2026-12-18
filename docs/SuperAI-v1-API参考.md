# SuperAI v1 API 参考

由 `python tools/check_contracts.py --write` 生成。

以下为完整产品 API 设计。当前可执行接口见 [MVP 说明](SuperAI-MVP.md)。

API 的事务、幂等及跨模块约束见 [架构定案](SuperAI-架构定案与实施顺序.md)。

## 操作

| 操作 | 模块 | 请求 | 成功结果 | 语义 |
| --- | --- | --- | --- | --- |
| `project.register` | project | `ProjectRegisterRequest` | `ProjectRegisterResponse` | 同 projectId 及相同定位重放返回原登记，归属变更须显式迁移。 |
| `context.import` | context | `ContextImportRequest` | `ContextImportResponse` | 按 sourceId/sourceRevision/contentHash 去重，分段提交并保存 checkpoint，失败保留已有记录。 |
| `context.search` | context | `ContextSearchRequest` | `ContextSearchResponse` | 只查询授权项目范围，返回原文和来源，撤回条目不进入新快照。 |
| `context.snapshot` | context | `ContextSnapshotRequest` | `ContextSnapshotResponse` | 冻结来源版本、实际文本、选择顺序与截断位置，同一 requestId 返回原快照。 |
| `adapter.describe` | adapters | `AdapterDescribeRequest` | `AdapterDescribeResponse` | 按当前版本和环境声明经验证能力。 |
| `task.dispatch` | orchestration | `TaskDispatchRequest` | `TaskDispatchResponse` | 先写意图再持久受理，相同 attemptId 同内容返回原回执，内容冲突拒绝，未知执行保持资源占用。 |
| `task.start` | host | `TaskStartRequest` | `TaskStartResponse` | 事务预留唯一 executionId，重复请求查原执行，启动结果未知时阻止重复调用。 |
| `task.inspect` | host | `TaskInspectRequest` | `TaskInspectResponse` | 保留 unknown，观察时间与运行事实分别记录。 |
| `task.stop` | host | `TaskStopRequest` | `TaskStopResponse` | 记录停止意图并调用可用适配器，回执本身不能释放写入范围。 |
| `task.confirmStopped` | host | `TaskConfirmStoppedRequest` | `TaskConfirmStoppedResponse` | 只在有不再写入证据时转换，原子核对并发结果，保留迟到回包。 |
| `result.publish` | host | `ResultPublishRequest` | `ResultPublishResponse` | 同尝试同版本内容不可变，清单完整后发布，同版本重放返回原摘要。 |
| `result.collect` | collection | `ResultCollectRequest` | `ResultCollectResponse` | 回执标明实际副本或引用及摘要，按条目去重，盘满回滚，跨归属复制须核对授权引用。 |
| `handoff.export` | handoff | `HandoffExportRequest` | `HandoffExportResponse` | 检查决定均已收取，保存所需决定声明、项目标记、文件摘要、提交及计划版本，使用相对引用。 |
| `handoff.assess` | handoff | `HandoffAssessRequest` | `HandoffAssessResponse` | 检查真实 Git 现场和关键决定，ready 时 missing 为空，blocked 时给出缺项，启动前重查。 |

## Workspace

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `hostId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `locator` | `{"$ref": "#/$defs/Text"}` | 是 |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |

## Source

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `sourceId` | `{"$ref": "#/$defs/Text"}` | 是 |
| `sourceRevision` | `{"$ref": "#/$defs/Text"}` | 是 |
| `contentHash` | `{"$ref": "#/$defs/Hash"}` | 是 |
| `observedAt` | `{"$ref": "#/$defs/Timestamp"}` | 是 |

## Evidence

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `source` | `{"$ref": "#/$defs/Text"}` | 是 |
| `observedAt` | `{"$ref": "#/$defs/Timestamp"}` | 是 |
| `reference` | `{"$ref": "#/$defs/Text"}` | 是 |

## Resource

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `hostId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `resourceId` | `{"$ref": "#/$defs/Text"}` | 是 |
| `access` | `{"enum": ["read", "write"], "type": "string"}` | 是 |

## ContextItem

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `entryId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `boundary` | `{"$ref": "#/$defs/Boundary"}` | 是 |
| `source` | `{"$ref": "#/$defs/Source"}` | 是 |
| `text` | `{"$ref": "#/$defs/Text"}` | 是 |

## Entry

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `entryId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `kind` | `{"enum": ["copy", "reference"], "type": "string"}` | 是 |
| `content` | `{"$ref": "#/$defs/Text"}` | 是 |
| `contentHash` | `{"$ref": "#/$defs/Hash"}` | 是 |
| `boundary` | `{"$ref": "#/$defs/Boundary"}` | 是 |

## Error

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `code` | `{"enum": ["invalid_request", "unsupported_version", "not_found", "conflict", "blocked", "unavailable", "permission_denied", "integrity_error"], "type": "string"}` | 是 |
| `message` | `{"$ref": "#/$defs/Text"}` | 是 |
| `retryable` | `{"type": "boolean"}` | 是 |
| `details` | `{"items": {"$ref": "#/$defs/Text"}, "type": "array"}` | 是 |

## ProjectRegisterRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `boundary` | `{"$ref": "#/$defs/Boundary"}` | 是 |
| `workspace` | `{"$ref": "#/$defs/Workspace"}` | 是 |

## ProjectRegisterResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `revision` | `{"$ref": "#/$defs/Id"}` | 是 |

## ContextImportRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `sourceType` | `{"enum": ["codex", "superai", "note"], "type": "string"}` | 是 |
| `sourceLocator` | `{"$ref": "#/$defs/Text"}` | 是 |
| `boundary` | `{"$ref": "#/$defs/Boundary"}` | 是 |
| `checkpoint` | `{"type": ["string", "null"]}` | 是 |

## ContextImportResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `batchId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `imported` | `{"minimum": 0, "type": "integer"}` | 是 |
| `skipped` | `{"minimum": 0, "type": "integer"}` | 是 |
| `failedSources` | `{"items": {"$ref": "#/$defs/Text"}, "type": "array"}` | 是 |
| `checkpoint` | `{"type": ["string", "null"]}` | 是 |

## ContextSearchRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `query` | `{"$ref": "#/$defs/Text"}` | 是 |
| `limit` | `{"maximum": 100, "minimum": 1, "type": "integer"}` | 是 |

## ContextSearchResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `items` | `{"items": {"$ref": "#/$defs/ContextItem"}, "type": "array"}` | 是 |
| `hasMore` | `{"type": "boolean"}` | 是 |

## ContextSnapshotRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `entryIds` | `{"items": {"$ref": "#/$defs/Id"}, "type": "array", "uniqueItems": true}` | 是 |
| `maxCharacters` | `{"minimum": 1, "type": "integer"}` | 是 |

## ContextSnapshotResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `snapshotId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `contentHash` | `{"$ref": "#/$defs/Hash"}` | 是 |
| `entryIds` | `{"items": {"$ref": "#/$defs/Id"}, "type": "array", "uniqueItems": true}` | 是 |
| `truncated` | `{"type": "boolean"}` | 是 |

## AdapterDescribeRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `adapterId` | `{"$ref": "#/$defs/Id"}` | 是 |

## AdapterDescribeResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `adapterId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `adapterVersion` | `{"$ref": "#/$defs/Text"}` | 是 |
| `capabilities` | `{"items": {"enum": ["start", "inspect", "events", "cancel", "resume", "native_session"], "type": "string"}, "type": "array", "uniqueItems": true}` | 是 |
| `environment` | `{"$ref": "#/$defs/Text"}` | 是 |

## TaskDispatchRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `taskId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `planVersion` | `{"$ref": "#/$defs/Id"}` | 是 |
| `stepId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `originalRequestRef` | `{"$ref": "#/$defs/Text"}` | 是 |
| `task` | `{"$ref": "#/$defs/Text"}` | 是 |
| `adapterId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `adapterVersion` | `{"$ref": "#/$defs/Text"}` | 是 |
| `snapshotId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `workspace` | `{"$ref": "#/$defs/Workspace"}` | 是 |
| `resources` | `{"items": {"$ref": "#/$defs/Resource"}, "minItems": 1, "type": "array"}` | 是 |

## TaskDispatchResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `hostId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `state` | `{"$ref": "#/$defs/State"}` | 是 |
| `acceptedAt` | `{"$ref": "#/$defs/Timestamp"}` | 是 |

## TaskStartRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `expectedState` | `{"enum": ["accepted"], "type": "string"}` | 是 |

## TaskStartResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `executionId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `state` | `{"$ref": "#/$defs/State"}` | 是 |
| `nativeRef` | `{"type": ["string", "null"]}` | 是 |

## TaskInspectRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |

## TaskInspectResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `state` | `{"$ref": "#/$defs/State"}` | 是 |
| `stopRequested` | `{"type": "boolean"}` | 是 |
| `executionId` | `{"type": ["string", "null"]}` | 是 |
| `nativeRef` | `{"type": ["string", "null"]}` | 是 |
| `observedAt` | `{"$ref": "#/$defs/Timestamp"}` | 是 |

## TaskStopRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `reason` | `{"$ref": "#/$defs/Text"}` | 是 |

## TaskStopResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `stopRequested` | `{"const": true}` | 是 |
| `state` | `{"$ref": "#/$defs/State"}` | 是 |

## TaskConfirmStoppedRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `evidence` | `{"items": {"$ref": "#/$defs/Evidence"}, "minItems": 1, "type": "array"}` | 是 |

## TaskConfirmStoppedResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `state` | `{"const": "stopped"}` | 是 |

## ResultPublishRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `resultVersion` | `{"$ref": "#/$defs/ResultVersion"}` | 是 |
| `outcome` | `{"enum": ["completed", "failed", "stopped"], "type": "string"}` | 是 |
| `entries` | `{"items": {"$ref": "#/$defs/Entry"}, "minItems": 1, "type": "array"}` | 是 |
| `evidence` | `{"items": {"$ref": "#/$defs/Evidence"}, "minItems": 1, "type": "array"}` | 是 |

## ResultPublishResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `resultVersion` | `{"$ref": "#/$defs/ResultVersion"}` | 是 |
| `manifestHash` | `{"$ref": "#/$defs/Hash"}` | 是 |

## ResultCollectRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `resultVersion` | `{"$ref": "#/$defs/ResultVersion"}` | 是 |
| `entryIds` | `{"items": {"$ref": "#/$defs/Id"}, "minItems": 1, "type": "array", "uniqueItems": true}` | 是 |
| `destinationBoundary` | `{"$ref": "#/$defs/Boundary"}` | 是 |
| `exportGrantRefs` | `{"items": {"$ref": "#/$defs/Text"}, "type": "array"}` | 是 |

## ResultCollectResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `receiptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `resultVersion` | `{"$ref": "#/$defs/ResultVersion"}` | 是 |
| `entries` | `{"items": {"$ref": "#/$defs/Entry"}, "minItems": 1, "type": "array"}` | 是 |
| `collectedAt` | `{"$ref": "#/$defs/Timestamp"}` | 是 |

## HandoffExportRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `projectId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `attemptId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `resultVersion` | `{"$ref": "#/$defs/ResultVersion"}` | 是 |
| `snapshotId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `requiredDecisionIds` | `{"items": {"$ref": "#/$defs/Id"}, "type": "array", "uniqueItems": true}` | 是 |
| `requiredFiles` | `{"items": {"$ref": "#/$defs/Text"}, "minItems": 1, "type": "array"}` | 是 |
| `destinationBoundary` | `{"$ref": "#/$defs/Boundary"}` | 是 |
| `exportGrantRefs` | `{"items": {"$ref": "#/$defs/Text"}, "type": "array"}` | 是 |

## HandoffExportResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `handoffId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `contentHash` | `{"$ref": "#/$defs/Hash"}` | 是 |
| `relativeLocator` | `{"$ref": "#/$defs/Text"}` | 是 |

## HandoffAssessRequest

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `handoffId` | `{"$ref": "#/$defs/Id"}` | 是 |
| `workspace` | `{"$ref": "#/$defs/Workspace"}` | 是 |
| `planVersion` | `{"$ref": "#/$defs/Id"}` | 是 |

## HandoffAssessResponse

| 字段 | 定义 | 必填 |
| --- | --- | --- |
| `status` | `{"enum": ["ready", "blocked"], "type": "string"}` | 是 |
| `missing` | `{"items": {"$ref": "#/$defs/Text"}, "type": "array"}` | 是 |
| `evidence` | `{"items": {"$ref": "#/$defs/Evidence"}, "type": "array"}` | 是 |
| `observedAt` | `{"$ref": "#/$defs/Timestamp"}` | 是 |
