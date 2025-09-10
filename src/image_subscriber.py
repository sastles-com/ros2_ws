import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2

class ImageSubscriber(Node):
    def __init__(self):
        super().__init__('image_subscriber')
        self.subscription = self.create_subscription(
            Image,
            'camera/image_raw',  # 購読するトピック名
            self.listener_callback,
            10)
        self.subscription  # prevent unused variable warning
        self.bridge = CvBridge()

    def listener_callback(self, msg):
        try:
            # ROSのイメージメッセージをOpenCVの画像に変換
            cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")

            # 画像を表示
            cv2.imshow("Subscribed Camera Image", cv_image)
            key = cv2.waitKey(1)  # キー入力を待機
            if key == 27:
                exit()
            # cv2.imwrite("image.jpg", cv_image)
        except Exception as e:
            self.get_logger().error(f"Failed to convert image: {e}")

def main(args=None):
    rclpy.init(args=args)
    image_subscriber = ImageSubscriber()
    rclpy.spin(image_subscriber)

    # ノードを破棄
    image_subscriber.destroy_node()
    rclpy.shutdown()
    cv2.destroyAllWindows()

if __name__ == '__main__':
    main()


