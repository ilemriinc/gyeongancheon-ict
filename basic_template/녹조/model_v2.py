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
    
    [Version 2.1] 과소예측 개선 버전
    - 출력층: ReLU 제거 → Softplus (부드러운 양수 보장)
    - LSTM hidden: 32 → 48 (기상 영향력 복원)
    - Dropout 완화: 0.5 → 0.3
    - 바이어스 초기화: 평균 Chl-a 값으로 설정
    """
    def __init__(self, in_channels=8, weather_dim=7, weather_seq_len=14, init_bias=25.0):
        super().__init__()
        
        self.init_bias = init_bias  # 평균 Chl-a로 초기화
        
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
        
        # --- 2. Weather Encoder (LSTM) - 영향력 복원 ---
        self.weather_lstm = nn.LSTM(
            input_size=weather_dim, 
            hidden_size=48,      # [수정] 32 → 48
            num_layers=2, 
            batch_first=True,
            dropout=0.2          # [수정] 0.3 → 0.2
        )
        self.weather_fc = nn.Sequential(
            nn.Linear(48, 64),   # [수정] 입력 48
            nn.ReLU(),
            nn.Dropout(0.3)      # [수정] 0.5 → 0.3
        )
        
        # --- 3. Decoder (U-Net style) ---
        self.dec3 = nn.Sequential(
            nn.ConvTranspose2d(192, 64, 4, stride=2, padding=1),
            nn.BatchNorm2d(64), nn.ReLU()
        )
        self.dec2 = nn.Sequential(
            nn.ConvTranspose2d(128, 32, 4, stride=2, padding=1),
            nn.BatchNorm2d(32), nn.ReLU()
        )
        
        # [핵심 수정] 회귀 출력층 - ReLU 제거
        self.dec1_conv = nn.Sequential(
            nn.Conv2d(64, 32, 3, padding=1),
            nn.BatchNorm2d(32), nn.ReLU(),
        )
        self.dec1_out = nn.Conv2d(32, 1, 1)  # 최종 출력 (활성화 없음)
        
        # 출력층 바이어스 초기화 (평균 Chl-a 값)
        self._init_output_bias()
    
    def _init_output_bias(self):
        """출력층 바이어스를 평균 Chl-a로 초기화하여 과소예측 방지"""
        nn.init.constant_(self.dec1_out.bias, self.init_bias)
        nn.init.xavier_uniform_(self.dec1_out.weight)
    
    def forward(self, x, weather_seq):
        """
        Args:
            x: 위성 영상 (B, C, H, W)
            weather_seq: 기상 시퀀스 (B, T, F)
        
        Returns:
            Chl-a 농도 맵 (B, 1, H, W), 단위: μg/L
        """
        # Encoder
        e1 = self.enc1(x)       # (B, 32, H, W)
        e2 = self.enc2(e1)      # (B, 64, H/2, W/2)
        e3 = self.enc3(e2)      # (B, 128, H/4, W/4)
        
        # Weather Processing (LSTM)
        _, (h_n, _) = self.weather_lstm(weather_seq)
        w_feat = h_n[-1]        # (B, 48)
        w_feat = self.weather_fc(w_feat)  # (B, 64)
        
        # Feature Fusion
        w_expanded = w_feat.unsqueeze(-1).unsqueeze(-1).expand(-1, -1, e3.shape[2], e3.shape[3])
        e3_fusion = torch.cat([e3, w_expanded], dim=1)  # (B, 192, H/4, W/4)
        
        # Decoder with Skip Connections
        d3 = self.dec3(e3_fusion)       # (B, 64, H/2, W/2)
        d3 = torch.cat([d3, e2], dim=1) # Skip connection
        
        d2 = self.dec2(d3)              # (B, 32, H, W)
        d2 = torch.cat([d2, e1], dim=1) # Skip connection
        
        # 출력층 (Softplus로 양수 보장, 과소예측 방지)
        out = self.dec1_conv(d2)
        out = self.dec1_out(out)        # (B, 1, H, W)
        out = F.softplus(out)           # [핵심] ReLU 대신 Softplus (부드러운 양수)
        
        return out


# ============================================================
# Chl-a 변환 유틸리티 함수
# ============================================================
def ndci_to_chla(ndci):
    """
    NDCI → Chl-a 농도 변환 (2차 회귀식)
    
    수식: Chl-a = 14.039 + 86.115×NDCI + 194.325×NDCI²
    """
    return 14.039 + 86.115 * ndci + 194.325 * ndci**2


def chla_to_ndci(chla):
    """
    Chl-a 농도 → NDCI 역변환 (2차 방정식 해)
    """
    import numpy as np
    a = 194.325
    b = 86.115
    c = 14.039 - chla
    
    discriminant = b**2 - 4*a*c
    if isinstance(discriminant, (int, float)):
        if discriminant < 0:
            return None
        ndci = (-b + discriminant**0.5) / (2*a)
    else:
        discriminant = np.maximum(discriminant, 0)
        ndci = (-b + np.sqrt(discriminant)) / (2*a)
    
    return ndci


def get_alert_level(chla):
    """
    환경부 녹조 경보 단계 판정
    
    Returns:
        (단계명, 이모지, 색상코드)
    """
    if chla >= 100:
        return ("대발생", "🔴", "#D32F2F")
    elif chla >= 25:
        return ("경계", "🟠", "#FF9800")
    elif chla >= 15:
        return ("관심", "🟡", "#FFEB3B")
    else:
        return ("정상", "🟢", "#4CAF50")


def get_alert_level_array(chla_array):
    """
    배열 전체에 대한 경보 단계 판정
    
    Returns:
        경보 단계 배열 (0: 정상, 1: 관심, 2: 경계, 3: 대발생)
    """
    import numpy as np
    levels = np.zeros_like(chla_array, dtype=np.int32)
    levels[chla_array >= 15] = 1   # 관심
    levels[chla_array >= 25] = 2   # 경계
    levels[chla_array >= 100] = 3  # 대발생
    return levels


# 경보 기준 NDCI 임계값 (식 3 기준)
ALERT_THRESHOLDS = {
    'normal': {'chla': 0, 'ndci': chla_to_ndci(0)},
    'concern': {'chla': 15, 'ndci': chla_to_ndci(15)},
    'warning': {'chla': 25, 'ndci': chla_to_ndci(25)},
    'outbreak': {'chla': 100, 'ndci': chla_to_ndci(100)},
}
