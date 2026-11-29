import numpy as np

class DecisionTreeRegressor:
    def __init__(
        self,
        max_depth=8,
        min_samples_split=10,
        min_samples_leaf=5,
        max_features=None,
        random_state=None
    ) -> None:
        self.max_depth = max_depth
        self.min_samples_split = min_samples_split
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.rng = np.random.default_rng(random_state)

        self.root = None

    def _calculate_mse(self, y):
        return np.mean((y - np.mean(y)) ** 2)

    def _split_data(self, x, y, feature_idx, threshold):
        left_x = []
        left_y = []

        right_x = []
        right_y = []

        for i in range(len(x)):
            if x[i][feature_idx] >= threshold:
                right_x.append(x[i])
                right_y.append(y[i])
            else:
                left_x.append(x[i])
                left_y.append(y[i])

        return (
            np.array(left_x),
            np.array(left_y),
            np.array(right_x),
            np.array(right_y)
        )

    def _find_best_split(self, x, y):
        best_feature_idx = None
        best_threshold = None
        best_mse = float("inf")

        n_samples, n_features = x.shape

        if self.max_features is None:
            feature_indices = np.arange(n_features)

        else:
            if isinstance(self.max_features, float):
                n_selected = max(1, int(self.max_features * n_features))
            else:
                n_selected = min(self.max_features, n_features)

            feature_indices = self.rng.choice(
                n_features,
                size=n_selected,
                replace=False
            )

        for feature_idx in feature_indices:
            order = np.argsort(x[:, feature_idx])

            sorted_values = x[order, feature_idx]
            sorted_y = y[order]

            cumulative_sum = np.cumsum(sorted_y)
            cumulative_squared_sum = np.cumsum(sorted_y ** 2)

            split_positions = np.arange(
                self.min_samples_leaf,
                n_samples - self.min_samples_leaf + 1
            )

            valid_positions = (
                sorted_values[split_positions - 1]
                < sorted_values[split_positions]
            )

            split_positions = split_positions[valid_positions]

            if len(split_positions) == 0:
                continue

            left_sum = cumulative_sum[split_positions - 1]
            left_squared_sum = cumulative_squared_sum[split_positions - 1]

            right_sum = cumulative_sum[-1] - left_sum
            right_squared_sum = (cumulative_squared_sum[-1] - left_squared_sum)

            left_count = split_positions
            right_count = n_samples - split_positions

            left_sse = (left_squared_sum - (left_sum ** 2 / left_count))

            right_sse = (right_squared_sum - (right_sum ** 2 / right_count))

            weighted_mse = (left_sse + right_sse) / n_samples

            best_idx = np.argmin(weighted_mse)

            if weighted_mse[best_idx] < best_mse:
                best_mse = weighted_mse[best_idx]
                best_feature_idx = feature_idx

                position = split_positions[best_idx]

                best_threshold = (sorted_values[position - 1] + sorted_values[position]) / 2

        return best_feature_idx, best_threshold, best_mse

    def _build_tree(self, x, y, depth=0):
        if (
            depth >= self.max_depth
            or len(y) < self.min_samples_split
            or np.all(y == y[0])
        ):
            return self._create_leaf(y)

        feature_idx, threshold, best_mse = self._find_best_split(x, y)

        if feature_idx is None:
            return self._create_leaf(y)

        left_x, left_y, right_x, right_y = self._split_data(
            x, y, feature_idx, threshold
        )

        left_child = self._build_tree(left_x, left_y, depth + 1)
        right_child = self._build_tree(right_x, right_y, depth + 1)

        return {
            "feature_idx": feature_idx,
            "threshold": threshold,
            "left": left_child,
            "right": right_child
        }

    def _create_leaf(self, y):
        return {"value": np.mean(y)}

    def _predict_sample(self, sample, node):
        if "value" in node:
            return node["value"]

        feature_value = sample[node["feature_idx"]]

        if feature_value < node["threshold"]:
            return self._predict_sample(sample, node["left"])

        return self._predict_sample(sample, node["right"])

    def fit(self, x, y):
        x = np.asarray(x)
        y = np.asarray(y)

        if len(x) == 0 or len(y) == 0:
            raise ValueError("Training data cannot be empty.")

        if len(x) != len(y):
            raise ValueError("X and y must contain the same number of samples.")

        self.root = self._build_tree(x, y, depth=0)

        return self

    def predict(self, x):
        if self.root is None:
            raise ValueError("Model has not been trained. Call fit() first.")

        x = np.asarray(x)

        predictions = []

        for sample in x:
            prediction = self._predict_sample(sample, self.root)
            predictions.append(prediction)

        return np.array(predictions)
