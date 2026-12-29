import math
import statistics


FEATURE_NAMES = ("return_1", "return_5", "return_20", "rsi_14", "sma_20", "sma_50", "sma_200", "volatility_20", "volume_z")


def _mean(values):
    return sum(values) / len(values)


def _std(values):
    return statistics.pstdev(values) if len(values) > 1 else 0.0


def _feature_vector(bars, index):
    closes = [bar["close"] for bar in bars]
    volumes = [bar["volume"] for bar in bars]
    close = closes[index]
    returns = [
        closes[position] / closes[position - 1] - 1
        for position in range(max(1, index - 19), index + 1)
    ]
    changes = [
        closes[position] - closes[position - 1]
        for position in range(max(1, index - 13), index + 1)
    ]
    gains = sum(max(value, 0) for value in changes)
    losses = sum(max(-value, 0) for value in changes)
    rsi = 0.5 if gains == losses == 0 else (1.0 if losses == 0 else 1 - 1 / (1 + gains / losses))
    sma20 = _mean(closes[max(0, index - 19): index + 1])
    sma50 = _mean(closes[max(0, index - 49): index + 1])
    sma200 = _mean(closes[max(0, index - 199): index + 1])
    recent_volumes = volumes[max(0, index - 19): index + 1]
    volume_sd = _std(recent_volumes)
    volume_z = (volumes[index] - _mean(recent_volumes)) / volume_sd if volume_sd else 0.0
    return [
        closes[index] / closes[index - 1] - 1 if index >= 1 else 0.0,
        closes[index] / closes[max(0, index - 5)] - 1,
        closes[index] / closes[max(0, index - 20)] - 1,
        rsi - 0.5,
        close / sma20 - 1,
        close / sma50 - 1,
        close / sma200 - 1,
        _std(returns),
        volume_z,
    ]


def _sigmoid(value):
    if value >= 0:
        return 1 / (1 + math.exp(-min(value, 35)))
    exp_value = math.exp(max(value, -35))
    return exp_value / (1 + exp_value)


def _fit_logistic(rows, labels):
    means = [_mean([row[column] for row in rows]) for column in range(len(FEATURE_NAMES))]
    scales = [
        _std([row[column] for row in rows]) or 1.0
        for column in range(len(FEATURE_NAMES))
    ]
    normalized = [
        [(row[column] - means[column]) / scales[column] for column in range(len(FEATURE_NAMES))]
        for row in rows
    ]
    weights = [0.0] * len(FEATURE_NAMES)
    bias = 0.0
    learning_rate = 0.08
    regularization = 0.02
    for _ in range(500):
        weight_gradient = [0.0] * len(weights)
        bias_gradient = 0.0
        for row, label in zip(normalized, labels):
            error = _sigmoid(sum(weight * value for weight, value in zip(weights, row)) + bias) - label
            bias_gradient += error
            for column, value in enumerate(row):
                weight_gradient[column] += error * value
        count = len(rows)
        bias -= learning_rate * bias_gradient / count
        for column in range(len(weights)):
            gradient = weight_gradient[column] / count + regularization * weights[column]
            weights[column] -= learning_rate * gradient
    return means, scales, weights, bias


def forecast(bars, news_score):
    if len(bars) < 220:
        raise ValueError(f"At least 220 daily bars are required; received {len(bars)}")
    closes = [bar["close"] for bar in bars]
    rows = []
    labels = []
    class_returns = {0: [], 1: []}
    for index in range(200, len(bars) - 1):
        next_return = closes[index + 1] / closes[index] - 1
        rows.append(_feature_vector(bars, index))
        labels.append(int(next_return > 0))
        class_returns[int(next_return > 0)].append(next_return)
    if not rows or not class_returns[0] or not class_returns[1]:
        raise ValueError("Historical data does not contain examples for both market directions")

    means, scales, weights, bias = _fit_logistic(rows, labels)
    current = _feature_vector(bars, len(bars) - 1)
    normalized = [(value - mean) / scale for value, mean, scale in zip(current, means, scales)]
    raw_probability = _sigmoid(sum(weight * value for weight, value in zip(weights, normalized)) + bias)
    raw_probability = min(0.98, max(0.02, raw_probability))
    base_logit = math.log(raw_probability / (1 - raw_probability))
    probability = _sigmoid(base_logit + max(-1.0, min(1.0, news_score)) * 0.25)
    positive_return = _mean(class_returns[1])
    negative_return = _mean(class_returns[0])
    expected_return = probability * positive_return + (1 - probability) * negative_return
    recent_returns = [
        closes[index] / closes[index - 1] - 1
        for index in range(max(1, len(closes) - 20), len(closes))
    ]
    daily_volatility = _std(recent_returns)
    close = closes[-1]
    return {
        "direction_probability": probability,
        "expected_return": expected_return,
        "target_price": close * (1 + expected_return),
        "lower_price": max(0.0, close * (1 - daily_volatility)),
        "upper_price": close * (1 + daily_volatility),
        "current_price": close,
        "daily_volatility": daily_volatility,
        "technical_features": dict(zip(FEATURE_NAMES, current)),
        "sample_count": len(rows),
        "model_name": "regularized-logistic-technical-v1",
    }
