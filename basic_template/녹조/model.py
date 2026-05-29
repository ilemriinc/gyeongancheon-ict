import torch
import torch.nn as nn
import torch.nn.functional as F

class ResBlock(nn.Module):
    """Residual Block"""
    def __init__(self, channels):
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, 3, padding=1)
        self.bn1 = nn.BatchNorm2d(channels)
        self.conv2 = nn.Conv2d(channels, channels, 3, padding=1)
        self.bn2 = nn.BatchNorm2d(channels)
    
    def forward(self, x):
        residual = x
        x = F.relu(self.bn1(self.conv1(x)))
        x = self.bn2(self.conv2(x))
        return F.relu(x + residual)

class AlgaeNet(nn.Module):
    """
    CNN (Image) + LSTM (Weather Sequence) Hybrid Model
    - Modified to reduce weather dependency (Over-prediction fix)
    """
    def __init__(self, in_channels=8, weather_dim=7, weather_seq_len=14):
        super().__init__()
        
        # --- 1. Image Encoder (CNN) ---
        self.enc1 = nn.Sequential(
            nn.Conv2d(in_channels, 32, 3, padding=1),
            nn.BatchNorm2d(32), nn.ReLU(), ResBlock(32)
        )
        self.enc2 = nn.Sequential(
            nn.Conv2d(32, 64, 3, stride=2, padding=1),
            nn.BatchNorm2d(64), nn.ReLU(), ResBlock(64)
        )
        self.enc3 = nn.Sequential(
            nn.Conv2d(64, 128, 3, stride=2, padding=1),
            nn.BatchNorm2d(128), nn.ReLU(), ResBlock(128)
        )
        
        # --- 2. Weather Encoder (LSTM) ---
        # [수정] 기상 데이터 영향력 축소 (Hidden 64 -> 32, Dropout 강화)
        self.weather_lstm = nn.LSTM(
            input_size=weather_dim, 
            hidden_size=32,   # Reduced from 64
            num_layers=2, 
            batch_first=True,
            dropout=0.3
        )
        self.weather_fc = nn.Sequential(
            nn.Linear(32, 64), # Output feature size: 64
            nn.ReLU(),
            nn.Dropout(0.5)    # Increased dropout to prevent overfitting
        )
        
        # --- 3. Decoder (U-Net style) ---
        # Feature Fusion: Enc3(128) + Weather(64) = 192 channels
        self.dec3 = nn.Sequential(
            nn.ConvTranspose2d(192, 64, 4, stride=2, padding=1), # Adjusted input channels
            nn.BatchNorm2d(64), nn.ReLU()
        )
        self.dec2 = nn.Sequential(
            nn.ConvTranspose2d(128, 32, 4, stride=2, padding=1), # 64(Dec) + 64(Skip) = 128
            nn.BatchNorm2d(32), nn.ReLU()
        )
        self.dec1 = nn.Sequential(
            nn.Conv2d(64, 32, 3, padding=1), # 32(Dec) + 32(Skip) = 64
            nn.BatchNorm2d(32), nn.ReLU(),
            nn.Conv2d(32, 1, 1) # Output Logits
        )
    
    def forward(self, x, weather_seq):
        # x: (B, C, H, W)
        # weather_seq: (B, T, F)
        
        # Encoder
        e1 = self.enc1(x)       # (B, 32, H, W)
        e2 = self.enc2(e1)      # (B, 64, H/2, W/2)
        e3 = self.enc3(e2)      # (B, 128, H/4, W/4)
        
        # Weather Processing (LSTM)
        _, (h_n, _) = self.weather_lstm(weather_seq)
        w_feat = h_n[-1]        # (B, 32)
        w_feat = self.weather_fc(w_feat) # (B, 64)
        
        # Feature Fusion
        w_expanded = w_feat.unsqueeze(-1).unsqueeze(-1).expand(-1, -1, e3.shape[2], e3.shape[3])
        e3_fusion = torch.cat([e3, w_expanded], dim=1) # (B, 128+64=192, H/4, W/4)
        
        # Decoder
        d3 = self.dec3(e3_fusion)       # (B, 64, H/2, W/2)
        d3 = torch.cat([d3, e2], dim=1) # Skip connection
        
        d2 = self.dec2(d3)              # (B, 32, H, W)
        d2 = torch.cat([d2, e1], dim=1) # Skip connection
        
        out = self.dec1(d2)             # (B, 1, H, W)
        return out