## internal/ratelimit (Go 侧: 2 生产文件 / 992 行, 2 测试文件)
importer 数: 4
importer 示例: internal/agentloop, internal/llm, internal/server

### 本包内 // Parity: 注解指向的 Python 包 (2 个)
  framework/pipeline/stages/rate_limit.py, tests/test_social_rate_limiter.py

### Go 公开声明: 共 62 个, 前 40
  Acquire:181, AcquireLLMRequest:396, AcquireToolCall:404, callBucketValid:331, CallLimiter:111, CallLimiterOptions:65, CallLimitError:74, CallLimitsFromSection:280, CallLimitSpec:57, Check:426, CheckResult:316, clamp:130, clock:171, coerceFloat:335, coerceInt:188, CoerceInt:216, configOverrides:100, ConfigOverridesFunc:98, connect:382, counts:557, DefaultCallLimiter:364, DefaultDBPath:336, delayLocked:245, ensureSchema:400, Error:81, expandUser:368, forWindow:137, GetAllLimits:283, getAllLimits:291, GetAllLimitsWithOverrides:287, GetDailyCounts:549, GetWeeklyCounts:553, HasBucket:266, intp:27, IsCallLimitError:104, LimitCeiling:223, limitEntry:20, LimitEntryExists:218, limitOrder:29, limits:40