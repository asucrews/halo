#pragma once

#include "esphome/components/i2c/i2c.h"
#include "esphome/components/touchscreen/touchscreen.h"
#include "esphome/core/component.h"
#include "esphome/core/hal.h"

namespace esphome::cst3530 {

// Hynitron CST3530 (CST66xx family) capacitive touch controller, as fitted to
// the newer LilyGO T-Display-S3-Long (I2C 0x58, reset GPIO2, IRQ GPIO11).
// Protocol from LilyGO's hyn_driver_for_esp32 (hyn_cst66xx.c).
class CST3530Touchscreen final : public touchscreen::Touchscreen, public i2c::I2CDevice {
 public:
  void setup() override;
  void dump_config() override;

  void set_interrupt_pin(InternalGPIOPin *pin) { this->interrupt_pin_ = pin; }
  void set_reset_pin(GPIOPin *pin) { this->reset_pin_ = pin; }

 protected:
  void update_touches() override;
  bool write_cmd_(uint32_t cmd);
  bool read_info_();

  InternalGPIOPin *interrupt_pin_{};
  GPIOPin *reset_pin_{};
  uint32_t chip_type_{0};
  uint32_t fw_version_{0};
  uint16_t res_x_{0};
  uint16_t res_y_{0};
  bool info_ok_{false};
};

}  // namespace esphome::cst3530
