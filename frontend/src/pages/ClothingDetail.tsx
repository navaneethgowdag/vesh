import { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { GarmentReview } from '../components/wardrobe/GarmentReview';
import { AppShell } from '../components/layout/AppShell';
import { Button } from '../components/ui/Button';
import { useApp } from '../context/AppContext';
import { api } from '../services/api';

export function ClothingDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { wardrobe, refreshData, showToast } = useApp();
  const item = wardrobe.find((i) => i.id === id);
  const [isSaving, setIsSaving] = useState(false);
  const [revision, setRevision] = useState(0);

  const handleDelete = async () => {
    if (!id) return;
    if (!window.confirm('Are you sure you want to remove this garment from your wardrobe?')) {
      return;
    }
    setIsSaving(true);
    try {
      await api.clothing.delete(id);
      showToast?.('Garment removed from your wardrobe.', 'info');
      if (refreshData) await refreshData();
      navigate('/wardrobe');
    } catch (err: any) {
      showToast?.(err.message || 'Failed to remove garment.', 'info');
    } finally {
      setIsSaving(false);
    }
  };

  const reanalyze = async () => {
    if (!id) return;
    setIsSaving(true);
    try {
      await api.clothing.reanalyze(id);
      setRevision((n) => n + 1);
    } catch {
      showToast('Could not analyze garment.', 'info');
    } finally {
      setIsSaving(false);
    }
  };
  return (
    <AppShell>
      <div className="max-w-4xl mx-auto p-5 space-y-6">
        <Button variant="ghost" onClick={() => navigate('/wardrobe')}>
          Back to wardrobe
        </Button>
        <h1 className="font-serif text-3xl">Garment details</h1>
        {id && (
          <GarmentReview
            key={id + revision}
            id={id}
            item={item}
            onBusy={setIsSaving}
            onSaved={() => navigate('/wardrobe')}
          />
        )}
        <div className="flex gap-3">
          <Button variant="outline" disabled={isSaving} onClick={reanalyze}>
            Analyze again
          </Button>
          <Button variant="ghost" disabled={isSaving} onClick={handleDelete}>
            Remove garment
          </Button>
        </div>
      </div>
    </AppShell>
  );
}
