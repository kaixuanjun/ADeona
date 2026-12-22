"""CharTextCNN model definition (Embedding 64 + Conv1d k=2/3/4/5 + global max pool + MLP)."""
from __future__ import annotations

import torch
import torch.nn as nn

from common import CHANNELS, EMBED_DIM, KERNELS, MAX_LENGTH


class CharTextCNN(nn.Module):
    def __init__(
        self,
        vocab_size: int,
        embed_dim: int = EMBED_DIM,
        channels: int = CHANNELS,
        kernels: tuple[int, ...] = KERNELS,
        num_classes: int = 2,
        dropout: float = 0.3,
        padding_idx: int = 0,
    ) -> None:
        super().__init__()
        self.vocab_size = vocab_size
        self.embed_dim = embed_dim
        self.channels = channels
        self.kernels = tuple(kernels)
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=padding_idx)
        nn.init.normal_(self.embedding.weight, mean=0.0, std=0.05)
        with torch.no_grad():
            self.embedding.weight[padding_idx].zero_()
        # "valid" convolutions: output position i covers tokens [i, i+k-1]
        self.convs = nn.ModuleList(
            [nn.Conv1d(embed_dim, channels, kernel_size=k) for k in self.kernels]
        )
        self.dropout = nn.Dropout(dropout)
        self.fc1 = nn.Linear(channels * len(self.kernels), 128)
        self.fc2 = nn.Linear(128, num_classes)

    def forward(self, input_ids: torch.Tensor) -> torch.Tensor:
        # input_ids: [B, L] int64
        mask = (input_ids != 0).to(torch.float32)  # [B, L]
        emb = self.embedding(input_ids).transpose(1, 2)  # [B, E, L]
        pooled = []
        for conv, k in zip(self.convs, self.kernels):
            h = torch.relu(conv(emb))  # [B, C, L-k+1]
            valid = mask[:, k - 1 :].unsqueeze(1)  # windows whose last token is non-pad
            h = h * valid
            pooled.append(h.max(dim=2).values)
        x = torch.cat(pooled, dim=1)  # [B, C*K]
        x = self.dropout(x)
        x = torch.relu(self.fc1(x))
        x = self.dropout(x)
        return self.fc2(x)

    @torch.no_grad()
    def ad_probabilities(self, input_ids: torch.Tensor) -> torch.Tensor:
        return torch.softmax(self.forward(input_ids), dim=-1)[:, 1]
