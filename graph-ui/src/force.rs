//! A finite, overdamped spring solve in normalized map coordinates. The host
//! supplies a sparse graph and a scratch grid. Nothing runs on the paint loop.
use core::slice;

#[repr(C)]
#[derive(Clone, Copy, Default)]
pub struct Vertex {
    x: f32,
    y: f32,
    anchor_x: f32,
    anchor_y: f32,
    dx: f32,
    dy: f32,
    // A negative value fixes an existing record during a live insertion.
    mobility: f32,
    next: i32,
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct Spring {
    a: u32,
    b: u32,
    strength: f32,
}

// Visit each close pair once by inserting a point after checking its neighbors.
// The linked cell lists are rebuilt in place as the points move.
fn repel(points: &mut [Vertex], cells: &mut [i32], side: usize, gap: f32) {
    cells.fill(-1);
    let reach = gap * gap;
    for i in 0..points.len() {
        let p = points[i];
        let x = ((p.x + 0.5) / gap) as usize;
        let y = ((p.y + 0.5) / gap) as usize;
        for row in y.saturating_sub(1)..=(y + 1).min(side - 1) {
            for col in x.saturating_sub(1)..=(x + 1).min(side - 1) {
                let mut k = cells[row * side + col];
                while k >= 0 {
                    let j = k as usize;
                    let q = points[j];
                    k = q.next;
                    let mut dx = p.x - q.x;
                    let mut dy = p.y - q.y;
                    let d2 = dx * dx + dy * dy;
                    if d2 >= reach || (p.mobility < 0. && q.mobility < 0.) {
                        continue;
                    }
                    if d2 < reach * 0.0001 {
                        dx = gap * 0.05;
                        dy = if (i + j).is_multiple_of(2) { dx } else { -dx };
                    }
                    // A cheap approximation of the distance prevents tiny
                    // separations from stalling without a libm dependency.
                    let length = dx.abs().max(dy.abs()) + 0.375 * dx.abs().min(dy.abs());
                    let push = (1. - d2 / reach) * 0.76 * gap / length;
                    points[i].dx += dx * push;
                    points[i].dy += dy * push;
                    points[j].dx -= dx * push;
                    points[j].dy -= dy * push;
                }
            }
        }
        let cell = y * side + x;
        points[i].next = cells[cell];
        cells[cell] = i as i32;
    }
}

fn settle(points: &mut [Vertex], links: &[Spring], cells: &mut [i32], side: usize, gap: f32) {
    // Anchor tethers preserve parent neighborhoods. Short-range repulsion
    // keeps titles apart. Cool the springs before the final spacing passes.
    let travel = (2.5 * gap).min(0.27);
    let step = 0.19 * gap;
    for pass in 0..42 {
        let heat = ((26. - pass as f32) / 6.).clamp(0., 1.);
        for p in points.iter_mut() {
            p.dx = (p.anchor_x - p.x) * 0.21;
            p.dy = (p.anchor_y - p.y) * 0.21;
        }
        if heat > 0. {
            for link in links {
                let (i, j) = (link.a as usize, link.b as usize);
                let dx = points[j].x - points[i].x;
                let dy = points[j].y - points[i].y;
                let d2 = dx * dx + dy * dy;
                let rest = gap * (1.65 - 0.75 * link.strength);
                let rest2 = rest * rest;
                let pull = link.strength * (d2 - rest2) / (d2 + rest2);
                points[i].dx += dx * pull;
                points[i].dy += dy * pull;
                points[j].dx -= dx * pull;
                points[j].dy -= dy * pull;
            }
        }
        for p in points.iter_mut() {
            p.dx *= heat * p.mobility;
            p.dy *= heat * p.mobility;
        }
        repel(points, cells, side, gap);
        let mut moved: f32 = 0.;
        for p in points.iter_mut() {
            if p.mobility < 0. {
                continue;
            }
            let advance = |x: f32, force: f32, anchor: f32| {
                (x + (0.28 * force).clamp(-step, step))
                    .clamp(anchor - travel, anchor + travel)
                    .clamp(-0.5, 0.5)
            };
            let x = advance(p.x, p.dx, p.anchor_x);
            let y = advance(p.y, p.dy, p.anchor_y);
            moved = moved.max((x - p.x).abs()).max((y - p.y).abs());
            p.x = x;
            p.y = y;
        }
        if heat == 0. && moved < 0.00005 {
            break;
        }
    }
}

/// # Safety
/// The host lends three disjoint, aligned regions for n vertices, m springs
/// and (floor(1 / gap) + 1)^2 signed cell heads. Coordinates are in [-.5,.5].
#[no_mangle]
pub unsafe extern "C" fn relax(
    vertices: *mut Vertex,
    n: usize,
    springs: *const Spring,
    m: usize,
    grid: *mut i32,
    gap: f32,
) {
    let side = (1. / gap) as usize + 1;
    settle(
        slice::from_raw_parts_mut(vertices, n),
        slice::from_raw_parts(springs, m),
        slice::from_raw_parts_mut(grid, side * side),
        side,
        gap,
    );
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(x: f32, y: f32) -> Vertex {
        Vertex {
            x,
            y,
            anchor_x: x,
            anchor_y: y,
            mobility: 1.,
            ..Vertex::default()
        }
    }

    #[test]
    fn fixed_points_stay_put_and_springs_respect_anchors() {
        let mut points = [at(-0.5, 0.), at(0.5, 0.)];
        points[0].mobility = -1.;
        let links = [Spring {
            a: 0,
            b: 1,
            strength: 1.,
        }];
        settle(&mut points, &links, &mut [0; 25], 5, 0.25);
        assert_eq!(points[0].x, -0.5);
        assert_eq!(points[1].x, points[1].anchor_x - 0.27);
    }

    #[test]
    fn coincident_seeds_separate_inside_the_bounds() {
        let mut points = [at(0.5, -0.5); 2];
        settle(&mut points, &[], &mut [0; 25], 5, 0.25);
        for p in points {
            assert!(p.x.abs() <= 0.5 && p.y.abs() <= 0.5);
        }
        assert!((points[0].x - points[1].x).abs() + (points[0].y - points[1].y).abs() > 0.2);
    }
}
