import numpy as np
from scipy.spatial.transform import Rotation as R_scipy
import rclpy
from tf2_ros import Buffer, TransformListener
from sensor_msgs.msg import CameraInfo

class RotationalEgoMotion:
    def __init__(self, node, camera_info_topic='/sancho_camera/camera_info', camera_frame="nose_camera_link", base_frame="odom"):
        self.node = node
        self.camera_frame = camera_frame # Ensure this is the OPTICAL frame!
        self.base_frame = base_frame
        
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self.node)
        
        # Instead of storing prev_time, we store the actual previous rotation matrix
        self.prev_R = None 
        
        self.k = None
        self.k_inv = None
        
        self.node.get_logger().info(f"Waiting for camera intrinsics on {camera_info_topic}...")
        self.camera_info_sub = self.node.create_subscription(
            CameraInfo, camera_info_topic, self._camera_info_callback, 10
        )

    def _camera_info_callback(self, msg):
        self.k = np.array(msg.k).reshape((3, 3))
        self.k_inv = np.linalg.inv(self.k)
        self.node.get_logger().info("Camera intrinsics successfully loaded.")
        self.node.destroy_subscription(self.camera_info_sub)
        self.camera_info_sub = None

    def compensate(self, tracks, current_time_msg):
        if self.k is None:
            return None

        try:
            # FIX 1: Convert the image's exact timestamp to an rclpy Time object
            exact_image_time = rclpy.time.Time.from_msg(current_time_msg)
            
            # Lookup TF at the exact time the image was captured
            t = self.tf_buffer.lookup_transform(
                target_frame=self.base_frame,
                source_frame=self.camera_frame,
                time=exact_image_time, 
                timeout=rclpy.duration.Duration(seconds=0.05) # Allow minor interpolation
            )
            
            q = t.transform.rotation
            R_current = R_scipy.from_quat([q.x, q.y, q.z, q.w]).as_matrix()

            if self.prev_R is None:
                self.prev_R = R_current
                return None

            R_delta = R_current.T @ self.prev_R
            
            # NOTE: Verify in RViz if 'nose_camera_link' is already an optical frame!
            # If Z is pointing forward out of the lens, REMOVE this R_ros_to_opt multiplication.
            R_ros_to_opt = np.array([
                [ 0.0, -1.0,  0.0],
                [ 0.0,  0.0, -1.0],
                [ 1.0,  0.0,  0.0]
            ])
            R_delta_optical = R_ros_to_opt @ R_delta @ R_ros_to_opt.T
            
            H = self.k @ R_delta_optical @ self.k_inv
            
            if tracks:
                for track in tracks:
                    # Safety check to ensure track has a valid state
                    if track.mean is None or len(track.mean) < 2:
                        continue

                    center = np.array([track.mean[0], track.mean[1], 1.0])
                    warped_center = H @ center
                    
                    if warped_center[2] != 0:
                        warped_center /= warped_center[2]
                        # Directly modify ByteTrack's internal Kalman state
                        track.mean[0] = warped_center[0]
                        track.mean[1] = warped_center[1]

            # Update the stored matrix for the next frame ONLY on success
            self.prev_R = R_current
            return H

        except Exception as e:
            self.node.get_logger().warn(f"TF Lookup failed: {type(e).__name__} - {e}")
            # FIX 2: If we fail to get TF, the tracks will be updated by YOLOX uncompensated.
            # We MUST reset prev_R to prevent applying a massive 2-frame delta next loop.
            self.prev_R = None 
            return None