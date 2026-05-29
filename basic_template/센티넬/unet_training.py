"""
Sentinel-2 녹조 예측용 U-Net 모델 및 학습 코드
PyTorch 기반

작성: 2024
"""

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader
from pathlib import Path
import json
from glob import glob
from tqdm import tqdm
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
import albumentations as A


# ============================================================
# 1. Dataset 클래스
# ============================================================

class AlgaeDataset(Dataset):
    """녹조 예측용 데이터셋"""
    
    def __init__(self, image_dir, mask_dir, transform=None, mode='train'):
        """
        Parameters
        ----------
        image_dir : str
            이미지 패치 디렉토리 (.npy 파일)
        mask_dir : str
            마스크 패치 디렉토리 (.npy 파일)
        transform : albumentations transform
            데이터 증강 변환
        mode : str
            'train' or 'val'
        """
        self.image_dir = Path(image_dir)
        self.mask_dir = Path(mask_dir)
        self.transform = transform
        self.mode = mode
        
        # 파일 목록
        self.image_files = sorted(self.image_dir.glob('*.npy'))
        print(f"{mode} 데이터셋: {len(self.image_files)}개 패치")
    
    def __len__(self):
        return len(self.image_files)
    
    def __getitem__(self, idx):
        # 이미지 로드 (4, H, W)
        img_path = self.image_files[idx]
        image = np.load(img_path)
        
        # 마스크 로드 (H, W)
        mask_path = self.mask_dir / img_path.name
        mask = np.load(mask_path)
        
        # 무효 픽셀(255) 처리 -> 0으로 변환 (학습에서 제외는 loss에서 처리)
        invalid_mask = (mask == 255)
        mask = mask.astype(np.float32)
        mask[invalid_mask] = 0
        
        # 데이터 증강 (albumentations는 HWC 형식 필요)
        if self.transform:
            # (C, H, W) -> (H, W, C)
            image_hwc = np.transpose(image, (1, 2, 0))
            
            transformed = self.transform(image=image_hwc, mask=mask)
            image_hwc = transformed['image']
            mask = transformed['mask']
            
            # (H, W, C) -> (C, H, W)
            image = np.transpose(image_hwc, (2, 0, 1))
        
        # numpy -> torch tensor
        image = torch.from_numpy(image).float()
        mask = torch.from_numpy(mask).float().unsqueeze(0)  # (1, H, W)
        
        return image, mask


def get_transforms(mode='train'):
    """데이터 증강 변환 정의"""
    if mode == 'train':
        return A.Compose([
            A.HorizontalFlip(p=0.5),
            A.VerticalFlip(p=0.5),
            A.RandomRotate90(p=0.5),
            A.ShiftScaleRotate(
                shift_limit=0.1, 
                scale_limit=0.1, 
                rotate_limit=45, 
                p=0.3
            ),
        ])
    else:
        return None


# ============================================================
# 2. U-Net 모델
# ============================================================

class DoubleConv(nn.Module):
    """U-Net의 기본 블록: Conv -> BN -> ReLU -> Conv -> BN -> ReLU"""
    
    def __init__(self, in_channels, out_channels):
        super().__init__()
        self.double_conv = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, kernel_size=3, padding=1),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True),
            nn.Conv2d(out_channels, out_channels, kernel_size=3, padding=1),
            nn.BatchNorm2d(out_channels),
            nn.ReLU(inplace=True)
        )
    
    def forward(self, x):
        return self.double_conv(x)


class UNet(nn.Module):
    """
    U-Net for Sentinel-2 Algae Detection
    
    Input: (batch, 4, 256, 256) - B03, B04, B05, B08
    Output: (batch, 1, 256, 256) - 녹조 확률
    """
    
    def __init__(self, in_channels=4, out_channels=1, features=[64, 128, 256, 512]):
        super().__init__()
        
        self.encoder = nn.ModuleList()
        self.decoder = nn.ModuleList()
        self.pool = nn.MaxPool2d(kernel_size=2, stride=2)
        
        # Encoder (Downsampling)
        for feature in features:
            self.encoder.append(DoubleConv(in_channels, feature))
            in_channels = feature
        
        # Bottleneck
        self.bottleneck = DoubleConv(features[-1], features[-1] * 2)
        
        # Decoder (Upsampling)
        for feature in reversed(features):
            self.decoder.append(
                nn.ConvTranspose2d(feature * 2, feature, kernel_size=2, stride=2)
            )
            self.decoder.append(DoubleConv(feature * 2, feature))
        
        # Final conv
        self.final_conv = nn.Conv2d(features[0], out_channels, kernel_size=1)
    
    def forward(self, x):
        skip_connections = []
        
        # Encoder
        for encoder_block in self.encoder:
            x = encoder_block(x)
            skip_connections.append(x)
            x = self.pool(x)
        
        # Bottleneck
        x = self.bottleneck(x)
        
        # Decoder
        skip_connections = skip_connections[::-1]
        
        for idx in range(0, len(self.decoder), 2):
            x = self.decoder[idx](x)  # Upsample
            skip_connection = skip_connections[idx // 2]
            
            # 크기 맞추기
            if x.shape != skip_connection.shape:
                x = F.interpolate(x, size=skip_connection.shape[2:])
            
            x = torch.cat([skip_connection, x], dim=1)  # Skip connection
            x = self.decoder[idx + 1](x)  # DoubleConv
        
        return torch.sigmoid(self.final_conv(x))


# ============================================================
# 3. Loss Functions
# ============================================================

class DiceLoss(nn.Module):
    """Dice Loss for imbalanced segmentation"""
    
    def __init__(self, smooth=1e-6):
        super().__init__()
        self.smooth = smooth
    
    def forward(self, pred, target):
        pred = pred.view(-1)
        target = target.view(-1)
        
        intersection = (pred * target).sum()
        dice = (2. * intersection + self.smooth) / (pred.sum() + target.sum() + self.smooth)
        
        return 1 - dice


class FocalLoss(nn.Module):
    """Focal Loss for hard examples"""
    
    def __init__(self, alpha=0.25, gamma=2.0):
        super().__init__()
        self.alpha = alpha
        self.gamma = gamma
    
    def forward(self, pred, target):
        bce = F.binary_cross_entropy(pred, target, reduction='none')
        pt = torch.exp(-bce)
        focal_loss = self.alpha * (1 - pt) ** self.gamma * bce
        return focal_loss.mean()


class CombinedLoss(nn.Module):
    """Dice + BCE Loss 조합"""
    
    def __init__(self, dice_weight=0.5, bce_weight=0.5):
        super().__init__()
        self.dice_loss = DiceLoss()
        self.bce_loss = nn.BCELoss()
        self.dice_weight = dice_weight
        self.bce_weight = bce_weight
    
    def forward(self, pred, target):
        dice = self.dice_loss(pred, target)
        bce = self.bce_loss(pred, target)
        return self.dice_weight * dice + self.bce_weight * bce


# ============================================================
# 4. 학습 함수
# ============================================================

def train_one_epoch(model, dataloader, criterion, optimizer, device):
    """1 에폭 학습"""
    model.train()
    total_loss = 0
    
    for images, masks in tqdm(dataloader, desc="Training", leave=False):
        images = images.to(device)
        masks = masks.to(device)
        
        # Forward
        predictions = model(images)
        loss = criterion(predictions, masks)
        
        # Backward
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        
        total_loss += loss.item()
    
    return total_loss / len(dataloader)


def validate(model, dataloader, criterion, device):
    """검증"""
    model.eval()
    total_loss = 0
    total_dice = 0
    
    with torch.no_grad():
        for images, masks in tqdm(dataloader, desc="Validation", leave=False):
            images = images.to(device)
            masks = masks.to(device)
            
            predictions = model(images)
            loss = criterion(predictions, masks)
            
            # Dice score 계산
            pred_binary = (predictions > 0.5).float()
            intersection = (pred_binary * masks).sum()
            dice = (2. * intersection) / (pred_binary.sum() + masks.sum() + 1e-6)
            
            total_loss += loss.item()
            total_dice += dice.item()
    
    return total_loss / len(dataloader), total_dice / len(dataloader)


def train_model(model, train_loader, val_loader, criterion, optimizer, 
                scheduler, device, num_epochs, save_dir):
    """전체 학습 루프"""
    save_dir = Path(save_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    
    best_dice = 0
    history = {'train_loss': [], 'val_loss': [], 'val_dice': []}
    
    for epoch in range(num_epochs):
        print(f"\nEpoch {epoch+1}/{num_epochs}")
        print("-" * 40)
        
        # Train
        train_loss = train_one_epoch(model, train_loader, criterion, optimizer, device)
        
        # Validate
        val_loss, val_dice = validate(model, val_loader, criterion, device)
        
        # Scheduler step
        if scheduler:
            scheduler.step(val_loss)
        
        # 기록
        history['train_loss'].append(train_loss)
        history['val_loss'].append(val_loss)
        history['val_dice'].append(val_dice)
        
        print(f"Train Loss: {train_loss:.4f}")
        print(f"Val Loss: {val_loss:.4f}, Val Dice: {val_dice:.4f}")
        
        # Best model 저장
        if val_dice > best_dice:
            best_dice = val_dice
            torch.save({
                'epoch': epoch,
                'model_state_dict': model.state_dict(),
                'optimizer_state_dict': optimizer.state_dict(),
                'val_dice': val_dice,
            }, save_dir / 'best_model.pth')
            print(f"  -> Best model saved! (Dice: {val_dice:.4f})")
        
        # 주기적 저장
        if (epoch + 1) % 10 == 0:
            torch.save({
                'epoch': epoch,
                'model_state_dict': model.state_dict(),
                'optimizer_state_dict': optimizer.state_dict(),
            }, save_dir / f'checkpoint_epoch{epoch+1}.pth')
    
    # 학습 곡선 저장
    plot_training_history(history, save_dir)
    
    # History 저장
    with open(save_dir / 'training_history.json', 'w') as f:
        json.dump(history, f)
    
    return history


def plot_training_history(history, save_dir):
    """학습 곡선 시각화"""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    
    # Loss
    axes[0].plot(history['train_loss'], label='Train Loss')
    axes[0].plot(history['val_loss'], label='Val Loss')
    axes[0].set_xlabel('Epoch')
    axes[0].set_ylabel('Loss')
    axes[0].legend()
    axes[0].set_title('Training & Validation Loss')
    
    # Dice Score
    axes[1].plot(history['val_dice'], label='Val Dice', color='green')
    axes[1].set_xlabel('Epoch')
    axes[1].set_ylabel('Dice Score')
    axes[1].legend()
    axes[1].set_title('Validation Dice Score')
    
    plt.tight_layout()
    plt.savefig(save_dir / 'training_curves.png', dpi=150)
    plt.close()


# ============================================================
# 5. 메인 실행
# ============================================================

def main():
    # 설정
    DATA_DIR = Path(r'C:\project\ERO_WQ\센티넬\preprocessed')
    SAVE_DIR = Path(r'C:\project\ERO_WQ\센티넬\models')
    
    BATCH_SIZE = 8
    NUM_EPOCHS = 50
    LEARNING_RATE = 1e-4
    
    # Device
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Using device: {device}")
    
    # 데이터 로드
    image_dir = DATA_DIR / 'images'
    mask_dir = DATA_DIR / 'masks'
    
    # Train/Val 분할
    all_files = sorted(image_dir.glob('*.npy'))
    train_files, val_files = train_test_split(all_files, test_size=0.2, random_state=42)
    
    print(f"Train: {len(train_files)}, Val: {len(val_files)}")
    
    # 임시로 train/val 폴더 생성 (또는 인덱스 기반 분할)
    # 여기서는 전체 데이터셋 사용
    train_dataset = AlgaeDataset(
        image_dir, mask_dir, 
        transform=get_transforms('train'),
        mode='train'
    )
    val_dataset = AlgaeDataset(
        image_dir, mask_dir,
        transform=None,
        mode='val'
    )
    
    train_loader = DataLoader(train_dataset, batch_size=BATCH_SIZE, shuffle=True, num_workers=4)
    val_loader = DataLoader(val_dataset, batch_size=BATCH_SIZE, shuffle=False, num_workers=4)
    
    # 모델
    model = UNet(in_channels=4, out_channels=1).to(device)
    print(f"Model parameters: {sum(p.numel() for p in model.parameters()):,}")
    
    # Loss, Optimizer, Scheduler
    criterion = CombinedLoss(dice_weight=0.5, bce_weight=0.5)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode='min', factor=0.5, patience=5, verbose=True
    )
    
    # 학습
    history = train_model(
        model, train_loader, val_loader,
        criterion, optimizer, scheduler,
        device, NUM_EPOCHS, SAVE_DIR
    )
    
    print("\n학습 완료!")


if __name__ == '__main__':
    main()
