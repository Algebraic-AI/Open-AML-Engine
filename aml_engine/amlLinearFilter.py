# ----------------------------------------------------------------------------
#
#        A L G E B R A I C   A I
#
# Copyright (C) 2026 Algebraic AI
# SPDX-License-Identifier: GPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# ----------------------------------------------------------------------------

import numpy as np
import torch
import sys
from sklearn.metrics import confusion_matrix, cohen_kappa_score

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
if DEVICE == "cpu":
    print("CUDA not available", file=sys.stderr)


class LinearAtomWeightNetwork(torch.nn.Module):
    def __init__(
        self,
        in_features,
        out_features,
    ):
        super(LinearAtomWeightNetwork, self).__init__()
        self.layer = torch.nn.Linear(
            in_features=in_features,
            out_features=out_features,
            device=DEVICE,
        )

    def forward(self, tensor):
        return self.layer(tensor.float())


def train_loop(
    model: torch.nn.Module,
    epochs: int,
    optimizer: torch.optim.Optimizer,
    loss_fn,
    train_loader: torch.utils.data.DataLoader,
    validation_loader: torch.utils.data.DataLoader | None = None,
) -> dict[str, list[float]]:

    history = dict()
    history["train_loss"], history["train_acc"] = [], []
    if validation_loader is not None:
        history["val_loss"], history["val_acc"] = [], []

    print("training starts...")
    for epoch in range(epochs):

        model.train()
        running_loss = 0.0
        correct = 0
        total = 0

        for images, labels in train_loader:
            optimizer.zero_grad()
            images = images.to(DEVICE)
            labels = labels.to(DEVICE)
            output = model(images)

            loss = loss_fn(output, labels)

            loss.backward()
            optimizer.step()

            running_loss += loss.item() / labels.size(0)
            total += labels.size(0)
            _, predicted = torch.max(output, 1)
            correct += (predicted == labels).sum().item()
            print(epoch, correct / total)

        history["train_loss"].append(running_loss / len(train_loader))
        history["train_acc"].append(correct / total)

        print(f"Epoch {epoch}, train loss: {running_loss}, train acc: {correct / total}")  # fmt:skip

        if validation_loader is None:
            continue

        model.eval()
        correct = 0
        total = 0

        with torch.no_grad():
            for images, labels in validation_loader:
                images = images.to(DEVICE)
                labels = labels.to(DEVICE)
                output = model(images)

                loss = loss_fn(output, labels)

                running_loss += loss.item() / labels.size(0)
                total += labels.size(0)
                _, predicted = torch.max(output, 1)
                correct += (predicted == labels).sum().item()

        history["val_loss"].append(running_loss / len(validation_loader))
        history["val_acc"].append(correct / total)

        print(f"{9 * ' '}val loss: {running_loss}, val acc: {correct / total}")

    return history


class SimpleDataset(torch.utils.data.Dataset):
    def __init__(
        self,
        data: np.ndarray,
        labels: np.ndarray,
    ):
        self.data = torch.tensor(data, dtype=torch.half)
        self.labels = torch.LongTensor(labels)

        # Check activation values
        x = self.data
        x = x[x != 1]
        if len(x[x != -1]):
            raise ValueError("Atom activations must be +1 or -1 only")

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        return self.data[idx], self.labels[idx]


def get_dataloader(
    data: np.ndarray,
    labels: np.ndarray,
    batch_size: int,
) -> torch.utils.data.DataLoader:
    dataset = SimpleDataset(data, labels)
    dataloader = torch.utils.data.DataLoader(dataset, batch_size=batch_size)
    return dataloader


def test(model: torch.nn.Module, dataloader: torch.utils.data.DataLoader) -> float:
    model.eval()
    correct, total = 0, 0

    all_predicted = np.array([])
    all_labels = np.array([])

    with torch.no_grad():
        for inputs, labels in dataloader:
            inputs = inputs.to(DEVICE)
            labels = labels.to(DEVICE)

            outputs = model(inputs)

            total += labels.size(0)
            _, predicted = torch.max(outputs, 1)
            correct += (predicted == labels).sum().item()

            all_predicted = np.hstack((all_predicted, predicted.cpu()))
            all_labels = np.hstack((all_labels, labels.cpu()))

    kappa = cohen_kappa_score(all_labels, all_predicted)

    return correct / total, kappa


def linear_filter_confusion_matrix(
    model: torch.nn.Module, data: np.ndarray, labels: np.ndarray, batch_size: int
):

    model.eval()
    predictions = torch.tensor([]).to(DEVICE)
    true_values = torch.tensor([]).to(DEVICE)

    total = 0

    data_loader = get_dataloader(data, labels, batch_size)

    for images, labels in data_loader:
        images = images.to(DEVICE)
        labels = labels.to(DEVICE)

        outputs = model(images)
        _, predicted = torch.max(outputs, dim=1)

        predictions = torch.cat((predictions, predicted), 0)
        true_values = torch.cat((true_values, labels), 0)

        total += labels.shape[0]

    confusion = confusion_matrix(
        true_values.cpu(),
        predictions.cpu(),
    )
    return confusion


def compute_linear_filter(
    dataset_train_data: np.ndarray,
    dataset_train_labels: np.ndarray,
    dataset_val_data: np.ndarray,
    dataset_val_labels: np.ndarray,
    atomization_len: int,
    labels_len: int,
    batch_size: int,
    learning_rate: float,
    epochs: int,
):

    train_dataloader = get_dataloader(
        dataset_train_data,
        dataset_train_labels,
        batch_size,
    )
    validation_dataloader = get_dataloader(
        dataset_val_data,
        dataset_val_labels,
        batch_size,
    )
    network = LinearAtomWeightNetwork(in_features=atomization_len, out_features=labels_len)  # fmt:skip
    optimizer = torch.optim.Adam(params=network.parameters(), lr=learning_rate)
    loss_fn = torch.nn.CrossEntropyLoss()

    train_history = train_loop(
        network,
        epochs,
        optimizer,
        loss_fn,
        train_dataloader,
        validation_dataloader,
    )

    return (network, train_history)


def compute_linear_filter_accuracy(
    network,
    train_history,
    dataset_test_data,
    dataset_test_labels,
    batch_size,
):
    test_dataloader = get_dataloader(
        dataset_test_data,
        dataset_test_labels,
        batch_size,
    )
    accuracy, kappa = test(network, test_dataloader)
    max_val_acc = max(train_history["val_acc"])

    return (accuracy, kappa, max_val_acc)
