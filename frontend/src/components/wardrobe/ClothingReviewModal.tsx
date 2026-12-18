import { useState } from 'react';
import { GarmentReview } from './GarmentReview';
import { Modal } from '../ui/Modal';
import { Button } from '../ui/Button';
import { ClothingItem } from '../../types';
import { api } from '../../services/api';
import { useApp } from '../../context/AppContext';

interface ClothingReviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  items: ClothingItem[];
  initialIndex?: number;
  onItemAccepted?: (acceptedItem: ClothingItem) => void;
}

export function ClothingReviewModal({
  isOpen,
  onClose,
  items,
  initialIndex = 0,
  onItemAccepted,
}: ClothingReviewModalProps) {
  const [index, setIndex] = useState(initialIndex);
  const [busy, setBusy] = useState(false);
  const { refreshData, showToast } = useApp();
  // Keep the cursor on the next unreviewed item when the parent refreshes.
  const position = Math.min(index, items.length - 1);
  const item = items[position];
  if (!item) return null;
  const reject = async () => {
    if (!window.confirm('Remove this garment from your wardrobe?')) return;
    setBusy(true);
    try {
      await api.clothing.delete(item.id);
      await refreshData(true);
      if (items.length === 1) onClose();
    } catch {
      showToast('Could not remove this item.', 'info');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Review garment"
      subtitle={String(position + 1) + ' of ' + items.length}
      maxWidth="4xl"
    >
      <GarmentReview
        key={item.id}
        id={item.id}
        item={item}
        onBusy={setBusy}
        onSaved={() => {
          onItemAccepted?.(item);
          if (items.length === 1) onClose();
        }}
      />
      <div className="flex gap-2 mt-5">
        <Button variant="outline" disabled={busy} onClick={reject}>
          Reject item
        </Button>
        {items.length > 1 && (
          <>
            <Button variant="ghost" disabled={busy || !position} onClick={() => setIndex(position - 1)}>
              Previous
            </Button>
            <Button
              variant="ghost"
              disabled={busy || position === items.length - 1}
              onClick={() => setIndex(position + 1)}
            >
              Next
            </Button>
          </>
        )}
      </div>
    </Modal>
  );
}
