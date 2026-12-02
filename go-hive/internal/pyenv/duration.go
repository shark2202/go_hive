package pyenv

import (
	"math"
	"time"
)

// DurationFromSeconds converts a Python float() result into the timeout
// duration asyncio.wait_for applies upstream:
//
//   - NaN and negative infinity expire immediately (Python raises TimeoutError
//     before the awaited coroutine can finish);
//   - positive infinity, and finite values beyond the int64 nanosecond range,
//     wait effectively forever (saturated at math.MaxInt64);
//   - zero and negative finite values keep their exact conversion, which Go's
//     timers treat as an immediate expiry like asyncio.wait_for does.
//
// The saturation is deliberate: a direct float-to-int64 conversion of NaN or
// ±Inf is implementation-defined in Go (on amd64 it yields math.MinInt64, so
// even +Inf would expire immediately instead of waiting forever).
func DurationFromSeconds(seconds float64) time.Duration {
	switch {
	case math.IsNaN(seconds), math.IsInf(seconds, -1):
		return 0
	case math.IsInf(seconds, 1):
		return time.Duration(math.MaxInt64)
	}
	nanos := seconds * float64(time.Second)
	switch {
	case math.IsNaN(nanos):
		return 0
	case nanos >= float64(math.MaxInt64):
		return time.Duration(math.MaxInt64)
	case nanos <= float64(math.MinInt64):
		return 0
	}
	return time.Duration(nanos)
}
