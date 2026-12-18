import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from geometry_msgs.msg import PoseWithCovarianceStamped
from cv_bridge import CvBridge
import cv2
import os
from datetime import datetime

class DatasetSaver(Node):
    def __init__(self):
        super().__init__('dataset_saver')
        self.bridge = CvBridge()
        self.latest_x, self.latest_y = 0.0, 0.0
        self.last_save_time = self.get_clock().now()
        
        # --- Folder Setup ---
        # This creates a folder like: robot_dataset/session_20240327_143005
        base_dir = "robot_dataset"
        timestamp_folder = datetime.now().strftime("session_%Y%m%d_%H%M%S")
        self.save_path = os.path.join(base_dir, timestamp_folder)
        
        if not os.path.exists(self.save_path):
            os.makedirs(self.save_path)
            self.get_logger().info(f"Saving images to: {self.save_path}")

        # Subscriptions
        self.create_subscription(PoseWithCovarianceStamped, '/amcl_pose', self.pose_cb, 10)
        self.create_subscription(Image, '/sancho_camera/image_rect', self.img_cb, 10)

    def pose_cb(self, msg):
        self.latest_x = msg.pose.pose.position.x
        self.latest_y = msg.pose.pose.position.y

    def img_cb(self, msg):
        now = self.get_clock().now()
        elapsed = (now - self.last_save_time).nanoseconds / 1e9
        
        if elapsed >= 1.0:
            try:
                cv_img = self.bridge.imgmsg_to_cv2(msg, "bgr8")
                
                # Using ROS 2 message timestamp for the filename
                ts_sec = msg.header.stamp.sec
                ts_nanosec = msg.header.stamp.nanosec
                
                filename = f"img_{ts_sec}_{ts_nanosec}_{self.latest_x:.2f}_{self.latest_y:.2f}.jpg"
                full_path = os.path.join(self.save_path, filename)
                
                cv2.imwrite(full_path, cv_img)
                self.last_save_time = now
                # self.get_logger().info(f"Saved: {filename}") # Comment out to reduce terminal noise
            except Exception as e:
                self.get_logger().error(f"Failed to save image: {str(e)}")

def main():
    rclpy.init()
    node = DatasetSaver()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()