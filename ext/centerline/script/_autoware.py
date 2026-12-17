"""
Replicas of the Autoware code that turns lanelets into the planned path and validates it, with the same arithmetic
(including the cases where it produces NaN), so that the map can be checked without ROS:

  fine_centerline()   autoware_lanelet2_extension lib/utilities.cpp generateFineCenterline() with resamplePoints() and
                      findNearestIndexPair(): lanelet2_map_loader calls it (overwriteLaneletsCenterline, parameter
                      center_line_resolution) for every lanelet without a custom centerline
  decimate()          autoware_planning_validator utils.cpp resampleTrajectory(min_interval = 1.0)
  relative_angles()   autoware_planning_validator utils.cpp calcMaxRelativeAngles(): the check behind
                      trajectory_validation_relative_angle ("relative angle is too large")
"""

import math

import numpy as np

MIN_INTERVAL = 1.0  # planning_validator validate(): resampleTrajectory(trajectory, min_interval = 1.0)


def _segment_distances(points):
    """calculateSegmentDistances(): 3D distance of each segment (boost::geometry::distance, in double)"""
    return np.sqrt(((points[1:] - points[:-1]) ** 2).sum(axis=1))


def _accumulated_lengths(points):
    """calculateAccumulatedLengths(): [0, d01, d01 + d12, ...], std::partial_sum in double"""
    return np.r_[0.0, np.cumsum(_segment_distances(points))]


def _length(points):
    """
    lanelet::geometry::length() = boost::geometry::length(): the same segment distances, but summed in long double
    (x87 80 bit with GCC on x86-64 Linux) and then cast to double, so it differs by 1 ulp from the last accumulated
    length for about 1 line string in 4. This matters when a line string ends with a zero-length segment: Autoware then
    interpolates the last point on that segment (0 / 0 = NaN) whenever length() is the larger of the two. Same result as
    lanelet2.geometry.length() on 20000 random line strings. Where long double is double (e.g. Windows), this is the
    plain double sum
    """
    total = np.longdouble(0.0)
    for d in _segment_distances(points):
        total += np.longdouble(d)
    return float(total)


def _nearest_index_pair(acc, target):
    """findNearestIndexPair(): the segment (i, i + 1) of the line string used to interpolate target"""
    n = len(acc)
    if target < acc[1]:
        return 0, 1
    if target > acc[n - 2]:
        return n - 2, n - 1
    for i in range(1, n):
        if acc[i - 1] <= target <= acc[i]:
            return i - 1, i
    raise ValueError(f"no segment for arc length {target}")  # Autoware throws std::runtime_error


def _resample_points(points, num_segments):
    """
    resamplePoints(): num_segments + 1 points evenly spaced along the line string (3D). A zero-length segment chosen
    for interpolation gives 0 / 0 = NaN (or x / 0 = inf), as in Autoware: always for the first point when the line
    string starts with two points at the same place (findNearestIndexPair returns the first segment for target 0),
    and for the last point when it ends with two points at the same place and length() rounds above the last
    accumulated length (see _length)
    """
    acc = _accumulated_lengths(points)
    length = _length(points)
    out = np.empty((num_segments + 1, points.shape[1]))
    with np.errstate(divide="ignore", invalid="ignore"):
        for i in range(num_segments + 1):
            target = (i / num_segments) * length
            a, b = _nearest_index_pair(acc, target)
            # back_point + (direction_vector * (target_length - back_length) / segment_length)
            out[i] = points[a] + (points[b] - points[a]) * (target - acc[a]) / (acc[b] - acc[a])
    return out


def fine_centerline(left, right, resolution):
    """
    generateFineCenterline(): centerline of a lanelet from its left / right boundaries ([N, 3], driving direction,
    z = ele, 0 when absent as in lanelet2), one point every resolution m along the longer boundary; [M, 3].
    Both boundaries need at least 2 points (Autoware throws otherwise)
    """
    left_length, right_length = _length(left), _length(right)
    longer = left_length if left_length > right_length else right_length
    num_segments = max(int(math.ceil(longer / resolution)), 1)
    return (_resample_points(right, num_segments) + _resample_points(left, num_segments)) / 2


def decimate(points, min_interval=MIN_INTERVAL):
    """
    resampleTrajectory(): indices of the points kept, the first one and then each point more than min_interval (2D)
    from the last kept one; the points are not interpolated
    """
    keep = [0]
    for i in range(1, len(points)):
        if math.hypot(points[i][0] - points[keep[-1]][0], points[i][1] - points[keep[-1]][1]) > min_interval:
            keep.append(i)
    return keep


def relative_angles(points):
    """
    calcMaxRelativeAngles() for every vertex: |azimuth(p[k+1] -> p[k+2]) - azimuth(p[k] -> p[k+1])| normalized to
    [0, pi], the value at index k is the angle at points[k + 1]; [len(points) - 2]
    """
    if len(points) < 3:
        return np.zeros(0)
    d = np.diff(np.asarray(points, dtype=float)[:, :2], axis=0)
    azimuth = np.arctan2(d[:, 1], d[:, 0])
    return np.abs((azimuth[1:] - azimuth[:-1] + math.pi) % (2 * math.pi) - math.pi)
