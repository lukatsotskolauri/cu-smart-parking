import { useQuery } from '@tanstack/react-query';
import { useBookingChange, type Booking } from './bookings';
import { apiGet, apiGetBlob, apiPost, type Explanation } from './client';

export type PlateMethod = 'easyocr' | 'cnn' | 'mock';

export interface VisionStatus {
  easyocr: boolean;
  cnn: {
    weights: number;
    test_plates: number;
    test_segmented: number;
    test_char_accuracy: number;
    test_plate_accuracy: number;
    trained_at: string;
  } | null;
  method: PlateMethod;
}

export interface PlateResult {
  plate: string | null;
  confidence: number;
  method: PlateMethod;
  /** mock: no real reader could read the plate. */
  simulated: boolean;
  raw_text: string;
  /** Shares of the photo's width and height. */
  region: { x: number; y: number; width: number; height: number } | null;
  status: 'checked_in' | 'no_booking' | 'unreadable' | 'check_in_failed' | 'not_asked';
  booking: Booking | null;
  error_key: string | null;
  error_params: Record<string, unknown>;
  explanation: Explanation;
}

export const useVisionStatus = () =>
  useQuery({
    queryKey: ['vision-status'],
    queryFn: () => apiGet<VisionStatus>('/vision/status'),
    staleTime: 60_000,
  });

/** Reads the plate and checks in the booking of the car: a change to bookings like any other. */
export const useRecognizePlate = () =>
  useBookingChange((photo: Blob) => {
    const form = new FormData();
    form.append('image', photo, 'car.jpg');
    return apiPost<PlateResult>('/vision/recognize-plate', form);
  });

/** A synthetic photo of the driver's own plate, for trying it out (simulated). */
export const fetchSamplePlate = () => apiGetBlob('/vision/sample-plate');
