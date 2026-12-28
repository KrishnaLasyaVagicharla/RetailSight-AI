import { buildApiUrl } from '../services/api';

/**
 * Resolves any image path (Cloudinary HTTPS URL, local /uploads/... path, or static /images/... asset).
 */
export function resolveMediaUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  return buildApiUrl(path);
}

/**
 * Maps seeded DEMO inspection/detection paths to authentic local retail shelf & product photographs
 * in /images/* while ALWAYS preserving real user-uploaded images untouched.
 */

export function resolveShelfImage(
  path: string | null | undefined,
  options?: { isDemo?: boolean; shelfName?: string; conditionStatus?: string }
): { src: string | null; isStockDemoPhoto: boolean } {
  if (!path) return { src: null, isStockDemoPhoto: false };

  // Never override real user-uploaded / analyzed images
  const isDemoPath =
    Boolean(options?.isDemo) ||
    path.includes('/uploads/demo/') ||
    path.includes('demo_snacks_') ||
    path.includes('demo_dairy');

  if (!isDemoPath) {
    return { src: buildApiUrl(path), isStockDemoPhoto: false };
  }

  const lowerPath = path.toLowerCase();
  const lowerShelf = (options?.shelfName || '').toLowerCase();
  const lowerCond = (options?.conditionStatus || '').toLowerCase();

  if (lowerPath.includes('dairy') || lowerShelf.includes('dairy') || lowerCond === 'critical') {
    return { src: '/images/shelf_dairy_critical.jpg', isStockDemoPhoto: true };
  }
  if (lowerPath.includes('before')) {
    return { src: '/images/shelf_snacks_before.jpg', isStockDemoPhoto: true };
  }
  if (lowerPath.includes('after')) {
    return { src: '/images/shelf_snacks_after.jpg', isStockDemoPhoto: true };
  }
  return { src: '/images/shelf_snacks_after.jpg', isStockDemoPhoto: true };
}

export function resolveProductImage(
  path: string | null | undefined,
  options?: { isDemo?: boolean; label?: string; category?: string }
): { src: string | null; isStockDemoPhoto: boolean } {
  const isDemoPath =
    Boolean(options?.isDemo) ||
    !path ||
    path.includes('/uploads/demo/') ||
    path.includes('demo_snacks_') ||
    path.includes('demo_dairy');

  if (path && !isDemoPath) {
    return { src: buildApiUrl(path), isStockDemoPhoto: false };
  }

  const text = `${options?.label || ''} ${options?.category || ''}`.toLowerCase();
  if (text.includes('biscuit') || text.includes('parle') || text.includes('cookie')) {
    return { src: '/images/product_biscuits.jpg', isStockDemoPhoto: true };
  }
  if (text.includes('chip') || text.includes('snack') || text.includes('lay')) {
    return { src: '/images/product_chips.jpg', isStockDemoPhoto: true };
  }
  if (text.includes('juice') || text.includes('drink') || text.includes('beverage') || text.includes('milk') || text.includes('dairy')) {
    return { src: '/images/product_juice.jpg', isStockDemoPhoto: true };
  }
  return { src: path || '/images/shelf_snacks_before.jpg', isStockDemoPhoto: isDemoPath };
}
