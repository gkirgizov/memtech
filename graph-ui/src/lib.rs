//! Projection kernel. Each instance is owned by one graph canvas. JS lends us
//! aligned, non-overlapping slices in a reserved tail of linear memory.
#![cfg_attr(target_arch = "wasm32", no_std)]

#[cfg(all(not(test), target_arch = "wasm32"))]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    core::arch::wasm32::unreachable()
}

mod force;

use core::{
    f32::consts::{PI, TAU},
    slice,
};

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct Point {
    // Input. Seeds derive from stable node IDs, never from frame time.
    parent: f32,
    hop: f32,
    seed: f32,
    weight: f32,
    // World.
    x: f32,
    y: f32,
    z: f32,
    size: f32,
    // Screen.
    sx: f32,
    sy: f32,
    radius: f32,
    visible: f32,
}

#[inline]
fn hash(mut x: u32) -> u32 {
    x ^= x >> 16;
    x = x.wrapping_mul(0x7feb352d);
    x ^= x >> 15;
    x = x.wrapping_mul(0x846ca68b);
    x ^ (x >> 16)
}

#[inline]
fn unit(x: u32) -> f32 {
    (hash(x) >> 8) as f32 / 16777216.0
}

// Smooth angular approximation, sufficient for placement without a libm dependency.
fn sin(mut t: f32) -> f32 {
    t %= TAU;
    if t > PI {
        t -= TAU;
    }
    if t < -PI {
        t += TAU;
    }
    let y = 4.0 / PI * t - 4.0 / (PI * PI) * t * t.abs();
    y + 0.225 * (y * y.abs() - y)
}

fn orbit(i: usize, count: usize, portrait: bool) -> (f32, f32) {
    // A staggered ellipse leaves a band of negative space under the focused star.
    const SIX: [(f32, f32); 6] = [
        (-0.218, -0.203),
        (0.094, -0.270),
        (0.272, -0.077),
        (0.212, 0.197),
        (-0.087, 0.260),
        (-0.301, 0.075),
    ];
    const TALL: [(f32, f32); 6] = [
        (-0.218, -0.261),
        (0.206, -0.202),
        (0.294, -0.054),
        (0.213, 0.219),
        (-0.21, 0.280),
        (-0.282, -0.051),
    ];
    if count == 6 {
        return if portrait { TALL[i] } else { SIX[i] };
    }
    if count == 1 {
        return (0.11, -0.235);
    }
    let t = (i as f32 + 0.27) * TAU / count as f32 + PI;
    let d = if count > 8 { 1.09 } else { 1.0 };
    (
        sin(t + PI * 0.5) * (0.273 + unit(i as u32) * 0.052) * d,
        sin(t) * (0.23 + unit(i as u32 + 7) * 0.045) * d,
    )
}

/// # Safety
/// `ptr` must address n writable Points in BFS order for the duration of the call.
#[no_mangle]
pub unsafe extern "C" fn layout(ptr: *mut Point, n: usize, width: f32, height: f32) {
    let pts = slice::from_raw_parts_mut(ptr, n);
    let first = pts.iter().filter(|p| p.hop == 1.).count();
    let w = width.min(height * 2.05);
    let h = height.min(width * 2.18);
    let span = w.min(h * 1.45).max(400.);
    let tall = w < h * 0.85;
    for i in 0..n {
        let mut p = pts[i];
        let k = p.seed as u32;
        let (u, v, r) = (unit(k), unit(k + 1), unit(k + 2));
        match p.hop as u32 {
            0 => {
                p.x = 0.;
                p.y = 0.;
                p.z = 0.;
                p.size = 9.4;
            }
            1 => {
                let (x, y) = orbit(i - 1, first, tall);
                p.x = x * w;
                p.y = y * h;
                // Negative weights indicate the path toward an enclosing level.
                p.z = if p.weight < 0. {
                    -0.30
                } else {
                    0.04 + 0.12 * u
                };
                p.size = 4.1 + 1.65 * p.weight.abs();
            }
            hop => {
                let parent = pts[p.parent as usize];
                let x = parent.x;
                let y = parent.y;
                let d = (x.abs() + y.abs()).max(1.);
                let (spread, bias) = match hop {
                    2 => (0.235, 0.39),
                    3 => (0.127, 0.17),
                    _ => (0.21, 0.24),
                };
                let radius = span * spread * (0.26 + v * 0.83);
                p.x = x + radius * (sin(TAU * u) + bias * x / d);
                p.y = y + radius * (sin(TAU * u + PI * 0.5) + bias * y / d) * 0.83;
                p.z = (0.21 + (hop - 2) as f32 * 0.21 + r * 0.36).min(0.975);
                p.size = if hop == 2 {
                    1.7 + v * 1.45
                } else {
                    0.68 + v * 1.12 + p.weight * 0.74
                };
            }
        }
        pts[i] = p;
    }
}

/// # Safety
/// `ptr` must reference the output of layout, with the same n.
#[no_mangle]
pub unsafe extern "C" fn project(
    ptr: *mut Point,
    n: usize,
    width: f32,
    height: f32,
    pan_x: f32,
    pan_y: f32,
    zoom: f32,
    drift_x: f32,
    drift_y: f32,
) {
    let pts = slice::from_raw_parts_mut(ptr, n);
    for p in pts {
        let depth = 1.0 - p.z * 0.38;
        let scale = 1.0 + (zoom - 1.) * depth;
        p.sx = width * 0.5 + p.x * scale + pan_x * depth + drift_x * p.z;
        p.sy = height * 0.458 + p.y * scale + pan_y * depth + drift_y * p.z;
        p.radius = p.size * (1. + (scale - 1.) * 0.28).clamp(0.6, 1.85);
        let pad = 16. * p.radius;
        p.visible = if p.sx < -pad || p.sy < -pad || p.sx > width + pad || p.sy > height + pad {
            0.
        } else {
            1.
        };
    }
}

/// # Safety
/// `ptr` must reference n projected Points.
#[no_mangle]
pub unsafe extern "C" fn pick(ptr: *const Point, n: usize, x: f32, y: f32, pad: f32) -> i32 {
    // Padding determines eligibility. Rank eligible stars by distance alone
    // so a larger or nearer star cannot steal a hit on a dimmer one's center.
    // Exact ties follow paint order (lower indices are painted on top).
    let mut best = f32::INFINITY;
    let mut hit = -1;
    for (i, p) in slice::from_raw_parts(ptr, n).iter().enumerate() {
        if p.visible == 0. {
            continue;
        }
        let radius = if p.hop < 2. {
            pad + 9.
        } else {
            pad * 0.48 + p.radius
        };
        let distance_sq = (p.sx - x) * (p.sx - x) + (p.sy - y) * (p.sy - y);
        if distance_sq < radius * radius && distance_sq < best {
            best = distance_sq;
            hit = i as i32;
        }
    }
    hit
}

#[inline]
fn lerp(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}

fn noise(x: f32, y: f32) -> f32 {
    let (a, b) = (x as u32, y as u32);
    let key = a + b * 65537;
    let smooth = |v: f32| v * v * (3. - 2. * v);
    let (u, v) = (smooth(x - a as f32), smooth(y - b as f32));
    lerp(
        lerp(unit(key), unit(key + 1), u),
        lerp(unit(key + 65537), unit(key + 65538), u),
        v,
    )
}

fn mist(mut x: f32, mut y: f32) -> f32 {
    let (mut v, mut a) = (0., 0.52);
    for _ in 0..6 {
        v += a * noise(x, y);
        (x, y) = (x * 1.94 + 7.2, y * 2.08 + 2.7);
        a *= 0.5;
    }
    v
}

/// A low-resolution, domain-warped density map, generated once per page.
/// # Safety
/// `ptr` must reference w*h writable bytes.
#[no_mangle]
pub unsafe extern "C" fn clouds(ptr: *mut u8, w: usize, h: usize) {
    let pixels = slice::from_raw_parts_mut(ptr, w * h);
    for (i, p) in pixels.iter_mut().enumerate() {
        let x = (i % w) as f32 / w as f32;
        let y = (i / w) as f32 / h as f32;
        let warp = mist(x * 3.5 + 13., y * 3.5 + 18.);
        let f = mist(4.8 * x + warp * 2.2 + 9., 4.2 * y + warp * 2.8 + 1.);
        let v = ((f - 0.28) * 1.95).clamp(0., 1.);
        *p = (255. * v * v) as u8;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn nearby_stars_are_individually_selectable_across_depths() {
        let near = Point {
            visible: 1.,
            sx: 100.,
            sy: 100.,
            radius: 6.,
            ..Point::default()
        };
        let far = Point {
            hop: 3.,
            sx: 105.,
            z: 0.87,
            radius: 1.65,
            ..near
        };
        let hidden = Point {
            visible: 0.,
            sx: 104.,
            ..far
        };
        let points = [near, far, hidden];
        for pad in [9., 19.] {
            let at = |x| unsafe { pick(points.as_ptr(), points.len(), x, 100., pad) };
            assert_eq!(at(100.), 0);
            assert_eq!(at(102.5), 0);
            assert_eq!(at(104.), 1);
            assert_eq!(at(105.), 1);
            assert_eq!(at(150.), -1);
        }
    }

    #[test]
    fn focus_and_pick_survive_pan() {
        let mut points = [Point::default(); 7];
        for p in &mut points[1..] {
            p.hop = 1.;
        }
        unsafe {
            let ptr = points.as_mut_ptr();
            layout(ptr, 7, 1200., 800.);
            project(ptr, 7, 1200., 800., 20., 0., 1., 0., 0.);
            assert_eq!(points[0].sx, 620.);
            for (i, p) in points.iter().enumerate() {
                assert_eq!(pick(ptr, 7, p.sx, p.sy, 12.), i as i32);
            }
            project(ptr, 7, 1200., 800., 3000., 0., 1., 0., 0.);
            assert!(points.iter().all(|p| p.visible == 0.));
        }
    }
}
