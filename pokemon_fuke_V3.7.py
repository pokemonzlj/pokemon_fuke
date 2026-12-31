# -*-coding:utf-8-*-
import os
import sys
from PIL import Image
import time
import threading
import _thread
from datetime import datetime, timedelta
from PIL import ImageGrab, Image, ImageOps
from adb_operations import ADBDevice
import math
import subprocess
import re
import random
import csv
import json
import cv2
from paddleocr import PaddleOCR
import numpy as np
import logging
"""
更新日志
V1.0
基础功能实现

V1.1~1.5
跟着游戏内容更新，适配界面更新

V1.6
1.兼容PVP第一次获胜的占卜弹窗
2.支持模拟器挂机，例如mumu：MuMuManager adb -v 0 connect通过cmd命令连接mumu模拟器

V2.0
1.引入百度PaddleOCR图像识别库，替换掉pytesseract，大幅提升文字识别准确度
2.pvp增加快速刷胜场模式，只跟人机对手进行对战

V2.1
1.修复战斗结束，竞技等级变化确认后，又弹出来玩偶宝箱的判定
2.调整第一次获胜后占卜界面的判定

V2.2
1.优化自动点个体值功能，能做到把一个60级以上精灵所有个体值都点满

V2.3
1.优化自动点个体值逻辑，当个体值点到50，会用个体值糖豆加

V2.4
1.增加PVP时自动使用技能的判定

V3.0
1.优化代码逻辑

V3.1
1.兼容最新版本更新后个体值按钮颜色变化
2.支持动态设置个体值点到多少后，再使用个体糖豆

V3.2
1.兼容6/17号最新版本更新后个体值按钮位置变化

V3.3
1.增加掉线保护，重新登录
2.增加顶号保护，重新登录
3.增加长久在线模式，支持自动好友电话pve

V3.4
1.优化精灵等级不足60级时，加个体值的兼容
2.增加不用道具的点个体值模式：个体值点到目标等级或精灵等级上限后自动切换下一行，最大个体值只需记录一次（每行上限相同）
3.PVP中可使用极巨化时，先极巨化再重新判断技能克制关系

V3.5
1.进一步优化技能使用，选择最合适的技能释放
2.当存在极巨化、极晶化，会使用
3.优化早上登录，自动签到、自动转盘抽奖

V3.6
1.完善自动在线模式，增加定时领取体力和任务奖励、每日纯人机PVP对战
2.增加世界树、天王酒馆、王者之路和好友体力任务，记录部分任务完成状态；好友体力每天6点后和23点后各执行一次
3.增加挖矿奖励领取和自动抢矿，每隔6小时检查一次，优先选择胜率100%的矿位
4.优化PVP技能与精灵选择，识别技能克制、抵抗和无效状态
5.合并并优化个体值加点模式，根据个体值上限和设置的阈值使用道具
6.增加图鉴种族值采集与搜索功能，支持记录精灵及其特殊形态的数据
7.优化游戏重启、掉线恢复以及签到、在线奖励等弹窗处理
8.增加每日公会任务，自动领取奖励、金币捐献和训练加速，并记录完成状态
9.增加好友小镇巡检，每隔6小时收取资源，并在牧场和钓鱼馆收获后重新开始生产
10.截图默认静默输出，保留失败和异常提示

V3.7
1.优化PVP匹配判定，只有识别到“玩家对战中心”和亮起的“在线匹配”按钮时才发起匹配
2.逐层处理首胜占卜、缎带、宝箱奖励等赛后弹窗，每次操作后重新截图确认，定时PVP异常重试时保留剩余匹配次数
3.扩展每天6点后的公会任务，挑战一次神兽守护并领取奖励，再进行一次公会冒险，未选精灵时自动选择并确认阵容
4.增加挑战神殿日常，每天6点后挑战一次奇迹神殿的全能考验，等待15秒后若仍在战斗则开启自动战斗，结算领奖后退出
5.分别记录神兽守护、公会冒险和挑战神殿的当天进度，避免重启后重复消耗次数
6.公会任务结束后领取孵化精灵和温泉蛋，收集最多3次温泉精华，不足3次时22点后再检查一次

"""

class fuke(ADBDevice):
    """电脑模拟器挂机，设置手机分辨率为1080*2400"""
    def __init__(self, device):
        ADBDevice.__init__(self, device)
        self.device_id = device
        self.bili = 1
        self.extra_distance = 0
        self.zhanli_repeat = 0
        self.ocr = PaddleOCR()
        logging.disable(logging.DEBUG)
        logging.disable(logging.WARNING)

    def analyse_pic_word(self, picname='', change_color=0):
        """识别图像中的文字, change_color=1或2为不同的二值化模式，其他不做处理"""
        try:
            path = os.path.dirname(__file__) + '/pic'
            if picname == '':
                pic = path + '/cut.png'
            else:
                pic = path + '/' + picname + '.png'
            img = Image.open(pic)
            img = img.convert('L')  # 转换为灰度图
            if change_color == 1:
                img = img.point(lambda x: 0 if x < 128 else 255)  # 二值化
            elif change_color == 2:
                img = img.point(lambda x: 0 if x < 251 else 255)  # 二值化
            # img.save(pic)
            img_np = np.array(img)  # 将 Image 对象转换为 numpy 数组
            result = self.ocr.ocr(img_np)
            if result == [None] or result is None:
                return ''
            return self.extract_ocr_content(result)
        except Exception as e:
            print(f"OCR识别异常: {e}")
            return ''

    def extract_ocr_content(self, content=[]):
        """对OCR识别到的内容进行取值和拼接，变成完整的一段内容"""
        ocr_result = content
        extracted_content = []
        for item in ocr_result[0]:  # item 的结构为 [位置信息, (识别内容, 置信度)]
            extracted_content.append(item[1][0])
        contains = ''.join(context for context in extracted_content if context)
        # print(contain)
        return contains

    def read_word(self, weizhi='up'):
        path = os.path.dirname(__file__) + '/pic'
        pic1_path = path + '/screenshot.png'
        pic = Image.open(pic1_path)
        cut_pic_path = path + '/cut.png'
        if weizhi == 'up':
            self.cut_pic((1068, 437), (1370, 510), '', 'pipeizhong')
            result = self.analyse_pic_word('pipeizhong', 0)
            if "匹配" in result:
                return 'battle'
            return ''
        elif weizhi == "competitor_name":  #对手的名字
            self.cut_pic((1266, 815), (1590, 875), '', 'competitor_name')
            result = self.analyse_pic_word('competitor_name')
            if result:
                print("对手：{}".format(result))
                return result
            print("未识别到对手信息")
            return ''
        # elif weizhi == 'level':
        #     pic.crop((int(890 * self.bili + self.extra_distance), 905, int(1020 * self.bili + self.extra_distance),
        #               980)).save(cut_pic_path)  # 适用于找到 确定 2个字
        #     pic_new = Image.open(cut_pic_path)
        #     pic_new = pic_new.convert('RGBA')
        #     pix = pic_new.load()
        #     for y in range(pic_new.size[1]):  # 二值化处理，这个阈值为R=95，G=95，B=95
        #         for x in range(pic_new.size[0]):  # size[0]即图片长度，size[1]即图片高度
        #             if 14 <= pix[x, y][0] <= 56 and 160 <= pix[x, y][1] <= 174 and 238 <= pix[x, y][2] <= 248:
        #                 return 'OK'
        #     return ''
        elif weizhi == 'taopao':  # 对方已经退出!
            self.cut_pic((1025, 430), (1350, 500), '', 'yitaopao')
            result = self.analyse_pic_word('yitaopao')
            if "已经退出" in result:
                return True
            elif "逃跑" in result:
                return True
            return False
        elif weizhi == 'diaoxian':  # 已经掉线!
            self.cut_pic((1025, 430), (1350, 500), '', 'yidiaoxian')
            result = self.analyse_pic_word('yidiaoxian')
            if "掉线" in result:
                return True
            if "已断开" in result:
                return True
            return False
        elif weizhi == 'caozuopinfan':  # 操作频繁的提醒!
            self.cut_pic((808, 410), (1600, 530), '', 'caozuopinfan')
            result = self.analyse_pic_word('caozuopinfan')
            if "慢点" in result:
                return True
            return False
        elif weizhi == 'hailuo':  # 保母曼波的海螺结算界面
            pic.crop((int(870 * self.bili + self.extra_distance), 755, int(1045 * self.bili + self.extra_distance),
                      770)).save(cut_pic_path)
            pic_new = Image.open(cut_pic_path)
            pic_new = pic_new.convert('RGBA')
            pix = pic_new.load()
            # pic_new=pic_new.convert('1')  #convert方法可以将图片转成黑白
            for y in range(pic_new.size[1]):  # 二值化处理，这个阈值为R=95，G=95，B=95
                for x in range(pic_new.size[0]):  # size[0]即图片长度，size[1]即图片高度
                    if 56 <= pix[x, y][0] <= 62 and 239 <= pix[x, y][1] <= 250 and 250 <= pix[x, y][2] <= 255:
                        return True
            return False
        elif weizhi == 'geti_confirm':
            self.cut_pic((1150, 750), (1250, 805), '', 'geti_confirm')
            result = self.analyse_pic_word('geti_confirm')
            if "确定" in result:
                return True
            return False
        elif weizhi == 'use_geti_item':
            self.cut_pic((1100, 660), (1290, 720), '', 'use_geti_item')
            result = self.analyse_pic_word('use_geti_item')
            if "道具" in result:
                return True
            return False

    def _recognize_transformation_button(self, img):
        """用OCR识别变身按钮，返回dynamax/terastallize/None。"""
        # 极巨化、极晶化和展开后的“取消”会共用近似区域。
        # 颜色和特效会互相污染，因此只以按钮文字作为变身依据。
        button_region = img.convert('RGB').crop((1000, 690, 1420, 850))
        button_region = button_region.resize(
            (button_region.width * 2, button_region.height * 2),
            Image.Resampling.LANCZOS
        )
        variants = [
            button_region,
            ImageOps.autocontrast(button_region.convert('L')),
        ]

        recognized_parts = []
        for variant in variants:
            try:
                result = self.ocr.ocr(np.array(variant))
                if result and result != [None]:
                    text = self.extract_ocr_content(result)
                    if text:
                        recognized_parts.append(text)
            except Exception as e:
                print(f"变身按钮OCR识别异常: {e}")
                return None

        button_text = re.sub(r'\s+', '', ''.join(recognized_parts))
        if "取消" in button_text:
            print("变身按钮OCR识别: 取消，不执行变身")
            return None

        has_dynamax = "极巨化" in button_text
        has_terastallize = "极晶化" in button_text
        if has_dynamax and has_terastallize:
            print(f"变身按钮OCR结果冲突，不执行变身: {button_text}")
            return None
        if has_dynamax:
            print(f"变身按钮OCR识别: {button_text}")
            return 'dynamax'
        if has_terastallize:
            print(f"变身按钮OCR识别: {button_text}")
            return 'terastallize'
        return None

    def _ocr_region(self, img, box):
        """识别截图指定区域内的文字。"""
        region = img.convert('RGB').crop(box)
        region = region.resize(
            (region.width * 2, region.height * 2),
            Image.Resampling.LANCZOS
        )
        try:
            result = self.ocr.ocr(np.array(region))
            if result and result != [None]:
                return self.extract_ocr_content(result)
        except Exception as e:
            print(f"精灵选择页OCR识别异常: {e}")
        return ''

    def _find_ocr_text_centers(self, img, box, keyword, *, exact=False):
        """返回指定区域内包含关键词的OCR文字中心坐标。"""
        region = img.convert('RGB').crop(box)
        try:
            result = self.ocr.ocr(np.array(region))
        except Exception as e:
            print(f"OCR按钮定位异常: {e}")
            return []

        centers = []
        if not result or result == [None] or not result[0]:
            return centers

        for points, (text, confidence) in result[0]:
            normalized_text = re.sub(r'\s+', '', text)
            if keyword not in normalized_text or (exact and keyword != normalized_text):
                continue
            center_x = int(sum(point[0] for point in points) / len(points) + box[0])
            center_y = int(sum(point[1] for point in points) / len(points) + box[1])
            centers.append((center_x, center_y))
        return centers

    def _find_advantaged_pokemon(self, img):
        """在精灵选择页中返回第一个带绿色上箭头的精灵卡片坐标。"""
        img_rgb = img.convert('RGB')
        pokemon_cards = [
            ((850, 370), (620, 350)),
            ((1420, 370), (1200, 350)),
            ((1990, 370), (1780, 350)),
            ((850, 720), (620, 700)),
            ((1420, 720), (1200, 700)),
            ((1990, 720), (1780, 700)),
        ]

        for (arrow_x, arrow_y), card_position in pokemon_cards:
            region = img_rgb.crop((arrow_x - 50, arrow_y - 70, arrow_x + 50, arrow_y + 70))
            green_pixels = sum(
                1 for r, g, b in region.getdata()
                if r <= 130 and g >= 140 and b >= 100 and g >= r * 1.25
            )
            if green_pixels >= 100:
                return card_position
        return None

    def _is_pokemon_confirmation(self, img):
        """通过左侧“确定”按钮文字识别精灵切换确认弹窗。"""
        confirm_button_text = self._ocr_region(img, (850, 520, 1150, 700))
        return "确定" in confirm_button_text

    def _handle_pokemon_selection(self, img):
        """处理PVP中主动或阵亡后出现的精灵选择页。"""
        title = self._ocr_region(img, (300, 100, 850, 240))
        if "选择精灵" not in title:
            return False

        if self._is_pokemon_confirmation(img):
            self.click(1030, 615)
            print("识别到精灵出战确认弹窗，已点击确定")
            return True

        pokemon_position = self._find_advantaged_pokemon(img)
        if not pokemon_position:
            print("已进入精灵选择页，未发现克制精灵，等待系统自动选择")
            return True

        self.click(*pokemon_position)
        print(f"检测到克制精灵，已点击精灵卡片{pokemon_position}")
        time.sleep(0.5)
        self.get_screenshot('pic')
        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        confirm_img = Image.open(path)
        if self._is_pokemon_confirmation(confirm_img):
            self.click(1030, 615)
            print("已点击确定，完成精灵切换")
        else:
            print("已选择克制精灵，暂未识别到确认弹窗")
        return True

    def _open_pokemon_selection(self):
        """点击技能栏右侧的精灵按钮并尝试处理选择页。"""
        self.click(1650, 950)
        print("可用技能均为抵抗或无效，已点击精灵按钮")
        time.sleep(0.5)
        self.get_screenshot('pic')
        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        self._handle_pokemon_selection(Image.open(path))
        return True

    def _classify_skills(self, img):
        """识别四个技能的状态：advantaged/neutral/resisted/invalid。"""
        skill_positions = [(373, 1000), (676, 1000), (979, 1000), (1282, 1000)]
        advantaged_color = (99, 214, 58)   # 绿色上箭头
        resisted_color = (216, 76, 59)     # 红色下箭头
        color_tolerance = 12
        img_rgb = img.convert('RGB')
        skills = []

        # 箭头会因动画和抗锯齿有少量偏移，扫描按钮上半部而不只取一个像素。
        for x, y in skill_positions:
            invalid_region = img_rgb.crop((x - 135, y - 100, x + 135, y + 40))
            invalid_pixels = sum(
                1 for r, g, b in invalid_region.getdata()
                if 180 <= r <= 245 and g <= 35 and b <= 50
            )

            left = max(0, x - 60)
            top = max(0, y - 80)
            right = min(img_rgb.width, x + 60)
            bottom = min(img_rgb.height, y + 30)
            region = img_rgb.crop((left, top, right, bottom))
            advantaged_pixels = sum(
                1 for r, g, b in region.getdata()
                if (abs(r - advantaged_color[0]) <= color_tolerance and
                    abs(g - advantaged_color[1]) <= color_tolerance and
                    abs(b - advantaged_color[2]) <= color_tolerance)
            )
            resisted_pixels = sum(
                1 for r, g, b in region.getdata()
                if (abs(r - resisted_color[0]) <= color_tolerance and
                    abs(g - resisted_color[1]) <= color_tolerance and
                    abs(b - resisted_color[2]) <= color_tolerance)
            )

            # “无效”斜章的深红色与抵抗箭头不同，且覆盖面积更大。
            # 无效状态的优先级最高，避免斜章中其他颜色导致误判为箭头。
            if invalid_pixels >= 100:
                effectiveness = 'invalid'
            elif advantaged_pixels >= 50:
                effectiveness = 'advantaged'
            elif resisted_pixels >= 50:
                effectiveness = 'resisted'
            else:
                effectiveness = 'neutral'
            skills.append((effectiveness, (x, y)))

        return skills

    def _find_skill(self, skills, effectiveness):
        """按从左到右的顺序返回指定克制关系的第一个技能。"""
        for current_effectiveness, position in skills:
            if current_effectiveness == effectiveness:
                return position
        return None

    def _choose_skill(self, skills):
        """排除无效技能，按“克制 > 随机普通 > 抵抗”选择技能。"""
        skill_position = self._find_skill(skills, 'advantaged')
        if skill_position:
            return 'advantaged', skill_position

        neutral_skills = [
            position for effectiveness, position in skills
            if effectiveness == 'neutral'
        ]
        if neutral_skills:
            return 'neutral', random.choice(neutral_skills)

        return 'switch', None

    def _is_skill_bar_visible(self, img):
        """检测当前是否已显示完整的四技能栏。"""
        img_rgb = img.convert('RGB')
        skill_x_positions = (373, 676, 979, 1282)
        visible_cards = 0

        # 四张技能卡的标题区域都有大面积亮色背景。先确认技能栏存在，
        # 避免在战斗动画或结算弹窗中把“没有箭头”误当成普通技能。
        for x in skill_x_positions:
            region = img_rgb.crop((x - 105, 860, x + 105, 930))
            bright_pixels = sum(
                1 for r, g, b in region.getdata()
                if r >= 225 and g >= 225 and b >= 215
            )
            if bright_pixels >= 5000:
                visible_cards += 1

        return visible_cards >= 3

    def check_and_click_skill(self):
        """检测极巨化和技能克制关系，并按对战规则点击。"""
        path = os.path.dirname(__file__) + '/pic'
        pic_path = path + '/screenshot.png'
        img = Image.open(pic_path)

        # 精灵阵亡时会直接进入选择页，必须在技能和变身判定前优先处理。
        if self._handle_pokemon_selection(img):
            return True

        transformation = self._recognize_transformation_button(img)

        if transformation == 'dynamax':
            if not self._is_skill_bar_visible(img):
                return False

            # 极巨化后技能图标会改变，不再用新图标的颜色重新判定。
            # 先根据极巨化前的箭头选定技能，极巨化后直接点击同一槽位。
            skill_type, skill_position = self._choose_skill(self._classify_skills(img))
            if skill_type == 'switch':
                return self._open_pokemon_selection()
            self.click(1235, 775)
            print("检测到极巨化按钮，已点击极巨化")
            time.sleep(0.5)
            self.get_screenshot('pic')
            self.click(*skill_position)
            print(f"极巨化前已选定{skill_type}技能{skill_position}，极巨化后按原槽位使用")
            return True
        elif transformation == 'terastallize':
            self.click(1165, 775)
            print("检测到极晶化按钮，已点击极晶化")
            time.sleep(0.5)
            self.get_screenshot('pic')
            img = Image.open(pic_path)
            self.click(1335, 680)
            print("已选择极晶化属性列表最右侧的一般属性")

        if not self._is_skill_bar_visible(img):
            return False

        skills = self._classify_skills(img)
        skill_type, skill_position = self._choose_skill(skills)
        if skill_type == 'switch':
            return self._open_pokemon_selection()
        if skill_type == 'advantaged':
            self.click(*skill_position)
            print(f"检测到技能克制，位置{skill_position}，点击成功")
            return True
        elif skill_type == 'neutral':
            self.click(*skill_position)
            print(f"未检测到克制技能，随机使用普通技能{skill_position}")
            return True

        return False

    @staticmethod
    def _pvp_button_lit(img, x, y, allow_blue=False):
        """排除弹窗遮罩下仍能读出文字的按钮。"""
        pixels = np.asarray(img.crop((x-90, y-28, x+90, y+28)).convert('RGB'))
        r, g, b = pixels.T
        visible = (r > 220) & (g > 120) & (b < 150)
        if allow_blue:
            visible |= (b > 205) & (g > 145) & (r < 110)
        return visible.mean() > 0.2

    def _handle_battle_end_check(self, x):
        """只处理当前截图最上层的一项，下一次判断必须重新截图。"""
        with Image.open(os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')) as img:
            bottom = (x-180, 820, x+180, 990)
            if self._pvp_button_lit(img, x, 916):
                text = ''.join(self._ocr_region(img, bottom).split())
                if text == '在线匹配' and '玩家对战中心' in self._ocr_region(img, (950, 0, 1450, 115)):
                    self._pvp_divined = False
                    return 'battle_end'

            # 缎带、宝箱奖励、等级升降等弹窗的按钮高度不同。
            for cx, cy in self._find_ocr_text_centers(img, bottom, '确定'):
                if abs(cx-x) <= 60 and self._pvp_button_lit(img, cx, cy, allow_blue=True):
                    self.click(cx, cy)
                    print(f'已确认PVP赛后弹窗({cx}, {cy})')
                    return 'handled'

            if '今日幸运数字' in self._ocr_region(img, (650, 730, 1050, 810)):
                if getattr(self, '_pvp_divined', False):
                    self.click(1910, 110)
                    print('已关闭首胜占卜')
                elif (self._pvp_button_lit(img, 1570, 815)
                      and '占卜' in self._ocr_region(img, (1400, 750, 1730, 870))):
                    self.click(1570, 815)
                    self._pvp_divined = True
                    print('已点击首胜占卜')
                    self.delay(3)
                else:
                    return 'continue'
                return 'handled'

            if '获得一个' in self._ocr_region(img, (920, 250, 1500, 340)):
                self.click(x, 572)
                print('已打开玩偶宝箱')
                self.delay(3)
                self.get_pic()
                return 'handled'

            if self.read_word('hailuo') and '确定' in self._ocr_region(img, (x-130, 710, x+130, 815)):
                self.click(x, 762)
                print('已确认海螺结算')
                return 'handled'
        return 'continue'

    def _wait_for_pvp_lobby(self, x, restart_on_disconnect):
        """每次发起匹配或退出前，使用新截图确认对战中心已就绪。"""
        for attempt in range(10):
            if attempt:
                self.delay(2)
            if not self.get_screenshot('pic'):
                continue
            if (restart_on_disconnect
                    and self.check_and_restart_network_disconnect(use_current_screenshot=True)):
                return 'restarted_disconnect'
            if self._handle_battle_end_check(x) == 'battle_end':
                return 'battle_end'
        print('未确认玩家对战中心的在线匹配按钮，停止本次PVP')
        return 'pvp_unrecognized'

    def _handle_insufficient_pokemon_dialog(self):
        """处理首次匹配时“出战精灵不足6只”的登录期提示弹窗。"""
        if not self.get_screenshot('pic'):
            return False
        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        img = Image.open(path)
        dialog_text = self._ocr_region(img, (700, 300, 1650, 520))
        if "不足6只" not in dialog_text and "继续匹配" not in dialog_text:
            return False

        confirm_buttons = self._find_ocr_text_centers(
            img, (850, 550, 1250, 750), "确定"
        )
        if not confirm_buttons:
            print("识别到出战精灵不足弹窗，但未识别到确定按钮")
            return False

        self.click(1029, 527)
        print("已勾选“本次登录不再提示”")
        self.delay(0.5)
        self.click(*confirm_buttons[0])
        print(f"已点击出战精灵不足弹窗的确定按钮{confirm_buttons[0]}")
        self.delay(1)
        return True

    def duizhan_battle(self, id='1163746998', only_robot=False, quick_battle=False,
                       scheduled_stop_hour=None, restart_on_disconnect=False,
                       battle_count=150):
        """执行指定次数PVP；定时流程可通过scheduled_stop_hour提前停止。"""
        self._pvp_remaining = battle_count
        for i in range(battle_count):
            x = int(1200 * self.bili + self.extra_distance)
            status = self._wait_for_pvp_lobby(x, restart_on_disconnect)
            if status != 'battle_end':
                return status
            if self._scheduled_pvp_stop_reached(scheduled_stop_hour):
                return 'scheduled_stop'
            self.click(x, 916)
            self._pvp_remaining -= 1
            print('已识别并点击在线匹配')
            if i == 0:
                self.delay(1)
                self._handle_insufficient_pokemon_dialog()
                time.sleep(4)
            else:
                time.sleep(5)  # 刚开始匹配多等一会
            if not self.get_screenshot('pic'):
                return 'pvp_unrecognized'
            if (restart_on_disconnect
                    and self.check_and_restart_network_disconnect(use_current_screenshot=True)):
                return 'restarted_disconnect'
            count = 0
            while 'battle' in self.read_word('up') and count < 28:
                time.sleep(3)  # 每3秒截屏
                if not self.get_screenshot('pic'):
                    return 'pvp_unrecognized'
                if (restart_on_disconnect
                        and self.check_and_restart_network_disconnect(use_current_screenshot=True)):
                    return 'restarted_disconnect'
                count += 1
            if count == 28 and 'battle' in self.read_word('up'):
                print('匹配超时，停止本次PVP')
                return 'pvp_unrecognized'

            if self._scheduled_pvp_stop_reached(scheduled_stop_hour):
                print(f"已到{scheduled_stop_hour}:00，本次匹配不点击开始，等待匹配自动结束")
                self.delay(20)
                status = self._wait_for_pvp_lobby(x, restart_on_disconnect)
                return 'scheduled_stop' if status == 'battle_end' else status

            competitor = self.read_word('competitor_name')
            if only_robot:
                if "大世界" in competitor:
                    # 包含大世界，非人机，跳过
                    print('非人机对手，直接不点击开始，跳过战斗')
                    time.sleep(20)
                elif "的" in competitor:
                    # 包含的，人机，开始战斗
                    self.click(x, 532)
                    print('匹配到对手，开始决斗!')
                else:
                    # 其他情况，非人机，跳过
                    print('非人机对手，直接不点击开始，跳过战斗')
                    time.sleep(20)
            else:
                self.click(x, 532)  # 点击开始
                print('匹配到对手，开始决斗!')

            for _ in range(80):
                time.sleep(5)
                if not self.get_screenshot('pic'):
                    continue
                if (restart_on_disconnect
                        and self.check_and_restart_network_disconnect(use_current_screenshot=True)):
                    return 'restarted_disconnect'
                result = self._handle_battle_end_check(x)
                if result == 'battle_end':
                    break
                if result == 'handled':
                    continue
                if quick_battle and self.check_and_click_skill():
                    continue

                # 处理逃跑和掉线
                if self.read_word('taopao'):
                    self.click(x, 615)
                    print("对方已逃跑!")
                    self.delay(2)
                    continue
                elif self.read_word('diaoxian'):
                    self.click(x, 615)
                    print("确认已掉线!")
                    self.delay(2)
                    continue

                if self.read_word('caozuopinfan'):
                    self.click(x, 640)
                    print("确认操作频繁!")
                    self.delay(2)
                    continue

            else:
                status = self._wait_for_pvp_lobby(x, restart_on_disconnect)
                if status != 'battle_end':
                    return status

            # 16点到达时不在战斗中强行关闭页面；完成当前场后再退出。
            if self._scheduled_pvp_stop_reached(scheduled_stop_hour):
                print(f"当前场次已结束，停止{scheduled_stop_hour}:00后的定时自动PVP")
                return 'scheduled_stop'

    def _scheduled_pvp_stop_reached(self, stop_hour):
        """定时PVP是否已到停止时刻；普通PVP不传参数，不受该限制。"""
        return stop_hour is not None and datetime.now().hour >= stop_hour

    def swipe(self, device_id, left_up_x=0, left_up_y=0, right_down_x=1080, right_down_y=1500, steps=200):
        """划动屏幕"""
        os.system("adb -s {} shell input swipe {} {} {} {} {}".format(device_id, left_up_x, left_up_y, right_down_x, right_down_y, steps))

    def _find_pokedex_list_entries(self, img):
        """识别图鉴左侧当前可见的精灵名称及卡片点击坐标。"""
        box = (280, 180, 650, 900)
        region = img.convert('RGB').crop(box)
        try:
            result = self.ocr.ocr(np.array(region))
        except Exception as e:
            print(f"图鉴精灵列表OCR识别异常: {e}")
            return []

        entries = []
        if not result or result == [None] or not result[0]:
            return entries

        for points, (text, confidence) in result[0]:
            name = re.sub(r'\s+', '', text or '')
            if not name or confidence < 0.5:
                continue
            center_y = int(sum(point[1] for point in points) / len(points) + box[1])
            if 190 <= center_y <= 880:
                entries.append((name, (450, center_y)))
        return sorted(entries, key=lambda entry: entry[1][1])

    def _read_pokedex_detail_name(self, img):
        """读取精灵图下方详情区域中的正式名称。"""
        text = self._ocr_region(img, (1160, 800, 1620, 900)) or ''
        name = re.sub(r'\s+', '', text)
        name = name.replace('(', '（').replace(')', '）')
        name = re.sub(r'（+', '（', name)

        # 带形态名称中的希腊字母容易被OCR识别成“中、+、0”等字符。
        # 优先使用“-Φ形态”一段识别出的符号校正括号前的同一形态标识。
        if '（' in name:
            base_name, suffix = name.split('（', 1)
            form_match = re.search(r'[-－]([^（）])形态', suffix)
            if form_match:
                form_symbol = form_match.group(1)
                if base_name and not base_name.endswith(form_symbol):
                    if base_name[-1] in {'中', '+', '0', 'O', 'o'}:
                        base_name = base_name[:-1] + form_symbol
                    else:
                        base_name += form_symbol
                name = base_name + '（' + suffix
        return name

    def _read_pokedex_race_values(self, img, detail_name=None):
        """以详情名称为准，读取当前精灵的六项种族值。"""
        name = detail_name or self._read_pokedex_detail_name(img)
        if not name:
            print("未识别到当前精灵名称")
            return None

        stat_boxes = [
            ("血量", (1040, 245, 1145, 310)),
            ("物攻", (1040, 310, 1145, 375)),
            ("物防", (1040, 375, 1145, 440)),
            ("特攻", (1040, 440, 1145, 505)),
            ("特防", (1040, 505, 1145, 570)),
            ("速度", (1040, 570, 1145, 635)),
        ]
        record = {"精灵名称": name}
        for stat_name, box in stat_boxes:
            text = self._ocr_region(img, box)
            numbers = re.findall(r'\d+', text or '')
            if not numbers:
                print(f"{name}未识别到{stat_name}种族值")
                return None
            value = int(numbers[0])
            if not 1 <= value <= 255:
                print(f"{name}的{stat_name}种族值识别异常: {value}")
                return None
            record[stat_name] = value

        record["种族值总和"] = sum(record[name] for name, _ in stat_boxes)
        return record

    def _load_pokedex_race_value_table(self, output_file):
        """读取已有CSV，按精灵名称返回记录，便于断点续采和去重。"""
        records = {}
        pending_file = self._pokedex_pending_file(output_file)
        for source_file in (output_file, pending_file):
            if not os.path.exists(source_file):
                continue
            try:
                with open(source_file, 'r', encoding='utf-8-sig', newline='') as file:
                    for row in csv.DictReader(file):
                        name = (row.get("精灵名称") or '').strip()
                        if name:
                            records[name] = row
            except Exception as e:
                print(f"读取种族值数据表失败，已跳过{source_file}: {e}")
        return records

    def _pokedex_pending_file(self, output_file):
        """返回CSV被占用时使用的待合并文件路径。"""
        root, extension = os.path.splitext(output_file)
        return root + '.pending' + extension

    def _save_pokedex_race_value_table(self, output_file, records):
        """原子写入CSV，避免采集过程中退出造成数据表损坏。"""
        fieldnames = [
            "精灵名称", "血量", "物攻", "物防",
            "特攻", "特防", "速度", "种族值总和"
        ]
        output_dir = os.path.dirname(output_file)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
        temp_file = output_file + '.tmp'
        with open(temp_file, 'w', encoding='utf-8-sig', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            for record in records.values():
                writer.writerow({
                    field: record.get(field, '') for field in fieldnames
                })

        pending_file = self._pokedex_pending_file(output_file)
        for attempt in range(3):
            try:
                os.replace(temp_file, output_file)
                if os.path.exists(pending_file):
                    try:
                        os.remove(pending_file)
                    except OSError as e:
                        print(f"正式数据已保存，但清理待合并文件失败: {e}")
                return True
            except PermissionError:
                if attempt < 2:
                    print(
                        f"种族值CSV正在被占用，1秒后进行第{attempt + 2}次保存重试"
                    )
                    time.sleep(1)

        try:
            os.replace(temp_file, pending_file)
            print(
                f"正式CSV仍被Excel/WPS占用，本轮数据已安全保存到: {pending_file}"
            )
            print("关闭正式CSV后再次运行，程序会自动合并待保存数据")
        except OSError as e:
            print(f"正式CSV和待合并文件均无法写入，请关闭占用文件: {e}")
            return False
        return False

    def _read_first_pokedex_detail_name(self, entries, path):
        """点击当前页第一只精灵并读取详情名称，用于判断列表是否到底。"""
        if not entries:
            return None
        list_name, position = entries[0]
        self.click(*position)
        self.delay(1)
        self.get_screenshot('pic')
        detail_name = self._read_pokedex_detail_name(Image.open(path))
        if not detail_name:
            self.delay(1)
            self.get_screenshot('pic')
            detail_name = self._read_pokedex_detail_name(Image.open(path))
        if detail_name:
            print(f"当前页第一只精灵详情名称: {detail_name}")
        else:
            print(f"未识别到当前页第一只精灵{list_name}的详情名称")
        return detail_name

    def _pokedex_record_total(self, record):
        """读取记录中的种族值总和，兼容CSV中的字符串数值。"""
        try:
            return int(record.get("种族值总和", 0))
        except (TypeError, ValueError):
            try:
                return sum(int(record[name]) for name in (
                    "血量", "物攻", "物防", "特攻", "特防", "速度"
                ))
            except (KeyError, TypeError, ValueError):
                return 0

    def _store_pokedex_record(
            self, record, records, output_file,
            compare_same_name_stats=False):
        """保存记录；同名且总和不同时，将较高种族值记录保存为mega名称。"""
        detail_name = record["精灵名称"]
        existing_record = records.get(detail_name)
        if existing_record is None:
            records[detail_name] = record
            self._save_pokedex_race_value_table(output_file, records)
            return detail_name

        if not compare_same_name_stats:
            print(f"{detail_name}已存在于种族值数据表，直接跳过")
            return None

        existing_total = self._pokedex_record_total(existing_record)
        current_total = self._pokedex_record_total(record)
        if existing_total == current_total:
            print(f"{detail_name}名称和种族值总和均一致，直接跳过")
            return None

        mega_name = 'mega' + detail_name
        if current_total > existing_total:
            mega_record = dict(record)
            higher_total = current_total
        else:
            mega_record = dict(existing_record)
            records[detail_name] = record
            higher_total = existing_total
        mega_record["精灵名称"] = mega_name
        records[mega_name] = mega_record
        self._save_pokedex_race_value_table(output_file, records)
        print(
            f"{detail_name}存在同名不同种族值形态，"
            f"较高总和{higher_total}已保存为{mega_name}"
        )
        return mega_name

    def _collect_pokedex_entries(
            self, entries, records, output_file, path,
            compare_same_name_stats=False):
        """采集一屏图鉴条目，可对同名形态追加种族值比较。"""
        for list_name, position in entries:
            self.click(*position)
            print(f"已点击图鉴精灵{list_name}{position}")
            self.delay(1)
            self.get_screenshot('pic')
            detail_img = Image.open(path)
            detail_name = self._read_pokedex_detail_name(detail_img)

            # 名称以精灵图下方详情区域为准；页面动画导致失败时重试一次。
            if not detail_name:
                self.delay(1)
                self.get_screenshot('pic')
                detail_img = Image.open(path)
                detail_name = self._read_pokedex_detail_name(detail_img)
            if not detail_name:
                print(f"{list_name}连续两次未读取到详情名称，跳过并继续")
                continue

            if detail_name in records and not compare_same_name_stats:
                print(f"{detail_name}已存在于种族值数据表，直接跳过")
                continue

            record = self._read_pokedex_race_values(
                detail_img, detail_name=detail_name
            )

            # 六项种族值OCR偶发失败时再截图重试一次。
            if record is None:
                self.delay(1)
                self.get_screenshot('pic')
                detail_img = Image.open(path)
                retry_name = self._read_pokedex_detail_name(detail_img)
                record = self._read_pokedex_race_values(
                    detail_img, detail_name=retry_name or detail_name
                )
            if record is None:
                print(f"{list_name}连续两次读取失败，跳过并继续")
                continue

            stored_name = self._store_pokedex_record(
                record, records, output_file,
                compare_same_name_stats=compare_same_name_stats
            )
            if stored_name is None:
                continue
            stored_record = records[stored_name]
            print(
                f"已录入{stored_name}: "
                f"{stored_record['血量']}/{stored_record['物攻']}/"
                f"{stored_record['物防']}/{stored_record['特攻']}/"
                f"{stored_record['特防']}/{stored_record['速度']}，"
                f"总和{stored_record['种族值总和']}"
            )

    def _pokedex_search_name(self, detail_name):
        """去掉详情名称的中英文括号部分，得到图鉴搜索词。"""
        search_name = re.split(r'[（(]', detail_name, maxsplit=1)[0].strip()
        # 同名高种族值形态由程序保存为“mega原名称”，恢复搜索时仍应
        # 映射回原始精灵名称，不能把mega前缀作为新的搜索词。
        if search_name.startswith('mega') and len(search_name) > 4:
            search_name = search_name[4:].strip()
        return search_name

    def _pending_pokedex_search_names(self, records):
        """生成搜索队列；若末条为已采集形态，则从对应原记录之后续跑。"""
        detail_names = list(records.keys())
        search_names = list(dict.fromkeys(
            search_name
            for detail_name in detail_names
            for search_name in [self._pokedex_search_name(detail_name)]
            if search_name
        ))
        if len(detail_names) < 2:
            return search_names

        last_detail_name = detail_names[-1]
        checkpoint_name = self._pokedex_search_name(last_detail_name)
        earlier_search_names = [
            self._pokedex_search_name(detail_name)
            for detail_name in detail_names[:-1]
        ]

        # 末条名称能映射到前面已有的原始名称时，说明它是搜索过程中
        # 追加的形态记录；否则视为尚未开始采集，不做断点跳过。
        if checkpoint_name not in earlier_search_names:
            return search_names

        checkpoint_index = search_names.index(checkpoint_name)
        pending_names = search_names[checkpoint_index + 1:]
        print(
            f"检测到上次采集断点{last_detail_name}，"
            f"跳过{checkpoint_index + 1}个已完成搜索词，"
            f"从后续{len(pending_names)}个名称继续"
        )
        return pending_names

    def _clear_pokedex_search_input(self):
        """聚焦搜索框并删除现有搜索文字。"""
        self.click(400, 145)
        self.delay(0.5)
        self._run_adb('shell input keyevent 123')
        delete_keys = ' '.join(['67'] * 80)
        cleared = self._run_adb(f'shell input keyevent {delete_keys}')
        self.delay(0.5)
        return cleared

    def _input_pokedex_search_text(self, search_name):
        """通过MuMuManager官方input_text接口输入中文搜索词。"""
        manager_dir = getattr(
            self, 'mumu_manager_dir', ADBDevice.DEFAULT_MUMU_MANAGER_DIR
        )
        manager_path = os.path.join(manager_dir, 'MuMuManager.exe')
        if not os.path.exists(manager_path):
            print(f"未找到MuMuManager，无法输入中文精灵名称: {manager_path}")
            return False

        command = [
            manager_path, 'control', '-v', '0', 'tool', 'cmd',
            '--cmd', 'input_text', '--text', search_name
        ]
        try:
            result = subprocess.run(
                command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding='utf-8', errors='replace'
            )
        except OSError as e:
            print(f"调用MuMuManager输入中文失败: {e}")
            return False
        if result.returncode != 0:
            error_text = (result.stderr or result.stdout or '').strip()
            print(f"MuMuManager输入中文失败: {error_text}")
            return False
        return True

    def collect_pokedex_mega_forms(self, records, output_file, path):
        """逐个搜索已有精灵名称，采集搜索结果中额外出现的Mega形态。"""
        search_names = self._pending_pokedex_search_names(records)
        print(f"基础列表采集完成，开始搜索{len(search_names)}个精灵名称的额外形态")

        for search_index, search_name in enumerate(search_names, start=1):
            if not self._clear_pokedex_search_input():
                print("清空图鉴搜索框失败，停止Mega形态采集")
                return False
            if not self._input_pokedex_search_text(search_name):
                print(f"无法输入搜索词“{search_name}”，停止Mega形态采集")
                return False

            self.click(625, 145)
            print(f"正在搜索[{search_index}/{len(search_names)}]: {search_name}")
            self.delay(2)

            previous_first_detail_name = None
            empty_pages = 0
            result_page = 1
            while True:
                self.get_screenshot('pic')
                result_img = Image.open(path)
                entries = self._find_pokedex_list_entries(result_img)
                if not entries:
                    empty_pages += 1
                    if empty_pages >= 2:
                        print(f"搜索“{search_name}”未识别到结果，继续下一个")
                        break
                    self.delay(1)
                    continue
                empty_pages = 0

                first_detail_name = self._read_first_pokedex_detail_name(
                    entries, path
                )
                if (first_detail_name
                        and first_detail_name == previous_first_detail_name):
                    print(f"搜索“{search_name}”的结果列表已遍历完成")
                    break
                if first_detail_name:
                    previous_first_detail_name = first_detail_name

                self._collect_pokedex_entries(
                    entries, records, output_file, path,
                    compare_same_name_stats=True
                )

                # 左侧搜索结果一列满屏可展示5只；不足一列说明结果已全部可见，
                # 采集当前页后直接处理下一个搜索词，避免无意义上滑。
                if len(entries) < 5:
                    print(
                        f"搜索“{search_name}”仅有{len(entries)}个可见结果，"
                        "不足一列，无需继续滑动"
                    )
                    break

                self.swipe_custom(500, 800, 500, 450, 800)
                result_page += 1
                print(f"已滑动“{search_name}”搜索结果，准备读取第{result_page}屏")
                self.delay(2)

            if not self._clear_pokedex_search_input():
                print("搜索完成后清空输入框失败，停止Mega形态采集")
                return False

        print("全部名称的Mega形态搜索采集完成")
        return True

    def collect_pokedex_mega_forms_from_table(self, output_file=None):
        """模式6：直接读取已有数据表，逐个搜索并补充Mega形态。"""
        output_file = output_file or os.path.join(
            os.path.dirname(__file__), 'pokemon_race_values.csv'
        )
        records = self._load_pokedex_race_value_table(output_file)
        if not records:
            print(f"种族值数据表为空或不存在，无法开始名称搜索: {output_file}")
            return False

        pending_file = self._pokedex_pending_file(output_file)
        if os.path.exists(pending_file):
            if self._save_pokedex_race_value_table(output_file, records):
                print("已将待保存的种族值数据合并到正式CSV")
            else:
                print("正式CSV仍被占用，本次继续使用待合并文件保存")

        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        print(f"已从数据表读取{len(records)}条精灵数据，开始逐个搜索额外形态")
        result = self.collect_pokedex_mega_forms(records, output_file, path)
        print(f"名称搜索采集结束，共保存{len(records)}条数据: {output_file}")
        return result

    def collect_pokedex_race_values(
            self, output_file=None, max_scrolls=None,
            collect_mega_forms=True):
        """遍历图鉴左侧精灵列表，采集六项种族值并保存到本地CSV。"""
        output_file = output_file or os.path.join(
            os.path.dirname(__file__), 'pokemon_race_values.csv'
        )
        records = self._load_pokedex_race_value_table(output_file)
        pending_file = self._pokedex_pending_file(output_file)
        if os.path.exists(pending_file):
            if self._save_pokedex_race_value_table(output_file, records):
                print("已将上次待保存的种族值数据合并到正式CSV")
            else:
                print("正式CSV仍被占用，本次继续使用待合并文件保存")
        print(f"开始采集精灵种族值，已有{len(records)}条记录")

        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        previous_first_detail_name = None
        empty_pages = 0
        page_index = 0

        while True:
            self.get_screenshot('pic')
            page_img = Image.open(path)
            entries = self._find_pokedex_list_entries(page_img)
            if not entries:
                empty_pages += 1
                print(f"第{page_index + 1}屏未识别到精灵列表")
                if empty_pages >= 2:
                    break
                self.delay(2)
                continue
            empty_pages = 0

            first_detail_name = self._read_first_pokedex_detail_name(
                entries, path
            )
            if (first_detail_name
                    and first_detail_name == previous_first_detail_name):
                print("滑动后首只精灵详情名称未变化，已到达列表末尾")
                break
            if first_detail_name:
                previous_first_detail_name = first_detail_name

            self._collect_pokedex_entries(
                entries, records, output_file, path
            )

            # 仅供调试时显式限制滑动次数；正式菜单调用不设置硬上限。
            if max_scrolls is not None and page_index >= max_scrolls:
                print(f"已达到调试滑动上限{max_scrolls}次，停止采集")
                break

            # 每次只上滑约350像素，保留前后两屏的重叠精灵，避免跨屏漏采。
            self.swipe_custom(500, 800, 500, 450, 800)
            print(f"已向上滑动左侧精灵列表，准备读取第{page_index + 2}屏")
            self.delay(2)
            page_index += 1

        if collect_mega_forms:
            self.collect_pokedex_mega_forms(records, output_file, path)

        print(f"种族值采集结束，共保存{len(records)}条数据: {output_file}")
        return output_file

    def add_geti(self, target_level=55):
        """逐行加点；达到传入阈值后，仅在可提升5点时使用道具。"""
        remaining = None
        row_values = {}
        row_limits = {}
        candidate_limits = {}  # 点数刚好用尽时，上限可能与最终值相等
        known_max = None  # 同一只精灵的六项个体值共用等级上限
        probe_needed = True
        completed = set()
        scrolls = 0
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        while True:
            if not self.get_screenshot('pic'):
                print("截图失败，停止个体值加点")
                return False
            img = Image.open(path)
            if remaining is None:
                remaining = self.read_geti_point_count(img)
                if remaining is None:
                    print("未能识别剩余点数，60秒后重试")
                    self.delay(60)
                    continue
                if known_max is None:
                    probe_needed = True

            pix = img.convert('RGBA').load()
            rows = []
            last_y = -100
            for y in range(330, 870):
                if 60 < pix[2022, y][0] <= 100 and 180 <= pix[2022, y][1] <= 205 and 210 <= pix[2022, y][2] <= 220:
                    if y - last_y > 10:
                        rows.append(y)
                    last_y = y

            pending = [y for y in rows if y not in completed]
            if not pending:
                if scrolls >= 2:
                    print("当前精灵的个体值处理完成")
                    return True
                self.swipe(self.device_id, 2022, 750, 2022, 350)
                self.delay(2)
                scrolls += 1
                row_values.clear()
                row_limits.clear()
                candidate_limits.clear()
                completed.clear()
                continue

            y = pending[0]
            if y not in row_values:
                value = self.read_geti_value(y)
                if value is None:
                    print(f"未识别到y={y}的个体值，停止加点")
                    return False
                row_values[y] = [value, False]
            value = row_values[y][0]
            if known_max is not None and value >= known_max and value < target_level:
                print(f"该行已达到精灵个体值上限{known_max}，切换下一行")
                completed.add(y)
                continue
            if y in row_limits and value >= row_limits[y] and value < target_level:
                print(f"该行已达到可确认上限{row_limits[y]}，切换下一行")
                completed.add(y)
                continue
            if value >= 60:
                completed.add(y)
                continue
            if remaining <= 0:
                print("免费个体值点已用尽，等待1小时恢复")
                self.delay(3600)
                remaining = None
                continue

            self.click(2022, y)
            self.delay(1)
            if not self.get_screenshot('pic'):
                return False
            if not self.read_word('geti_confirm'):
                if candidate_limits.get(y) == value:
                    # 点击未响应可能只是延迟；确认仍在同一行且点数充足后重试。
                    current = self.read_geti_value(y)
                    if not self.get_screenshot('pic'):
                        return False
                    available = self.read_geti_point_count(Image.open(path))
                    if current != value or available is None or available <= 0:
                        print('候选上限无法确认，停止加点')
                        return False
                    self.click(2022, y)
                    self.delay(2)
                    if not self.get_screenshot('pic'):
                        return False
                    if not self.read_word('geti_confirm'):
                        current = self.read_geti_value(y)
                        if current != value:
                            print('候选上限数值不一致，停止加点')
                            return False
                        known_max = value
                        probe_needed = False
                        completed.add(y)
                        print(f'候选上限{value}经重试确认，切换下一行')
                        continue
                    print('重试后已打开加点窗口，继续探测上限')
                    probe_needed = True
                    row_values[y][1] = False
                else:
                    print(f"y={y}未出现加点窗口，无法判断上限")
                    return False

            if value >= target_level and known_max is not None:
                if known_max - value >= 5:
                    print(f"已达到阈值{target_level}，已确认上限{known_max}，使用道具")
                    self.use_geti_item()
                    result = self._geti_value_after_item(y, value, path)
                    if result is None:
                        return False
                    if result == 'complete':
                        completed.add(y)
                    else:
                        row_values[y] = [result, False]
                else:
                    print(f"距离已确认上限{known_max}不足5点，保持{value}并换行")
                    self.click(1500, 780)
                    self.delay(1)
                    completed.add(y)
                continue

            if value < target_level and (known_max is not None or
                                         (row_values[y][1] and not probe_needed)):
                # 首次加一验证后，后续沿用计数，直到到达道具阈值。
                self.click(830, 455)
                self.delay(1)
                self.click(1200, 775)
                self.delay(1)
                self.click(1020, 640)
                self.delay(1)
                self._update_geti_row_value(row_values, y)
                remaining = self._finish_geti_free_point(remaining)
                continue

            # “最大”受可用点数限制，仅作为可达上限的下界。
            self.click(1570, 455)
            self.delay(1)
            if not self.get_screenshot('pic'):
                return False
            selected = self._read_geti_selected_points(Image.open(path))
            if selected is None or selected > remaining or value + selected > 60:
                print("最大可选点数识别异常，取消并停止")
                self.click(1500, 780)
                self.delay(1)
                return False
            print(f"当前个体值{value}，最大可选{selected}点，可达至少{value + selected}")
            if selected < remaining or value + selected == 60:
                row_limits[y] = value + selected
                known_max = value + selected
                print(f"已确认精灵个体值上限为{known_max}")
            elif selected == remaining:
                candidate_limits[y] = value + selected
            probe_needed = False

            if value >= target_level:
                if selected >= 5:
                    print(f"已达到阈值{target_level}，确认可提升5点，使用个体值道具")
                    self.use_geti_item()
                    result = self._geti_value_after_item(y, value, path)
                    if result is None:
                        return False
                    if result == 'complete':
                        completed.add(y)
                    else:
                        row_values[y] = [result, False]
                elif selected < remaining or value + 5 > 60:
                    print(f"距离上限不足5点，该行保持{value}并切换下一行")
                    self.click(1500, 780)
                    self.delay(1)
                    completed.add(y)
                else:
                    print("可用点数不足以确认是否能提升5点，等待恢复后重试")
                    self.click(1500, 780)
                    self.delay(1)
                    self.delay(3600)
                    remaining = None
                continue

            if selected == 0:
                print(f"该行已达可用上限{value}，切换下一行")
                self.click(1500, 780)
                self.delay(1)
                completed.add(y)
                continue

            # 恢复最小值，只消耗1点，避免超过使用道具的阈值。
            self.click(830, 455)
            self.delay(1)
            self.click(1200, 775)
            self.delay(1)
            self.click(1020, 640)
            self.delay(1)
            self._update_geti_row_value(row_values, y)
            remaining = self._finish_geti_free_point(remaining)

    def _read_geti_selected_points(self, img):
        """读取加点窗口中间选择的点数。"""
        text = self._ocr_region(img, (1090, 410, 1300, 485)) or ''
        match = re.fullmatch(r'\s*(\d{1,2})\s*', text)
        return int(match.group(1)) if match else None

    def _geti_value_after_item(self, y, previous_value, path):
        """道具使用后加号消失即完成；加号仍在时确认数值提升。"""
        for attempt in range(3):
            if not self.get_screenshot('pic'):
                return None
            img = Image.open(path)
            pix = img.convert('RGBA').load()
            button_visible = any(
                60 < pix[2022, scan_y][0] <= 100
                and 180 <= pix[2022, scan_y][1] <= 205
                and 210 <= pix[2022, scan_y][2] <= 220
                for scan_y in range(max(330, y - 10), min(870, y + 11))
            )
            if not button_visible:
                title = self._ocr_region(img, (1450, 100, 2150, 210)) or ''
                if '个体值' in title:
                    print(f'y={y}的加号已消失，该项已满，切换下一项')
                    return 'complete'
                print('尚未确认返回个体值页面，等待后重试')
            else:
                value = self.read_geti_value(y)
                if value is not None and value > previous_value:
                    return value
                print('使用道具后数值未确认，等待后重试')
            if attempt < 2:
                self.delay(2)
        print('使用道具后无法确认页面或加点结果，停止加点')
        return None

    def _update_geti_row_value(self, row_values, y):
        """首次加点后截图验证；验证通过后按每次成功确认加一计数。"""
        value, verified = row_values[y]
        if verified:
            row_values[y][0] = value + 1
            return
        self.get_screenshot('pic')
        actual = self.read_geti_value(y)
        if actual == value + 1:
            row_values[y] = [actual, True]
            print(f"y={y}加点验证成功: {value} -> {actual}，后续按点击计数")
        else:
            print(f"y={y}加点未能验证: 原值{value}，当前识别{actual}，下次重新识别")
            del row_values[y]

    def read_geti_point_count(self, img=None):
        """读取面板顶部“当前点数/上限”，识别失败返回None。"""
        if img is None:
            path = os.path.dirname(__file__) + '/pic/screenshot.png'
            img = Image.open(path)

        point_text = self._ocr_region(img, (1580, 155, 1910, 235))
        normalized_text = re.sub(r'\s+', '', point_text)
        print(f"检测到个体值点数量文字: {normalized_text}")
        match = re.search(r'(\d{1,2})\s*[/／|]\s*(\d{1,2})', normalized_text)
        if not match:
            return None

        current_points = int(match.group(1))
        max_points = int(match.group(2))
        if max_points <= 0 or current_points > max_points:
            print(f"个体值点数量不合理，忽略本次识别: {current_points}/{max_points}")
            return None
        print(f"个体值点数量: {current_points}/{max_points}，当前剩余{current_points}点")
        return current_points

    def _finish_geti_free_point(self, remaining_free_points):
        """记录一次免费加点；本批点数用尽后等待一小时。"""
        remaining_free_points = max(0, remaining_free_points - 1)
        if remaining_free_points > 0:
            print(f"本轮个体值点还剩{remaining_free_points}点，继续加点")
            return remaining_free_points

        print("本轮个体值点已全部用完，等待1小时恢复更多点数")
        self.delay(3600)
        return None

    def read_geti_value(self, y):
        """读取该行当前个体值数值，读取失败返回None"""
        self.cut_pic((1830, y - 15), (1960, y + 25), '', 'geti_value_check')
        result = self.analyse_pic_word('geti_value_check', 0)
        print(f"检测到个体值文字: {result}")
        nums = re.findall(r'\d+', result)
        if nums:
            return int(nums[0])
        return None

    def check_level_reached(self, y, target_level=50):
        """检查指定y坐标位置是否显示目标等级"""
        self.cut_pic((1830, y-15), (1960, y+25), '', 'level_target_check')
        result = self.analyse_pic_word('level_target_check', 0)
        print(f"检测到等级文字: {result}")
        target_str = str(target_level)
        if target_str in result or f"等级{target_str}" in result:
            print(f"确认该行个体值已到目标等级{target_level}")
            return True
        return False

    def use_geti_item(self):
        """使用个体值道具（个体值糖豆）"""
        # 点击使用道具按钮
        self.click(901, 745)
        print("点击使用道具按钮")
        self.delay(2)
        self.get_screenshot('pic')
        # 寻找个体值糖豆位置（3个位置依次检测）
        y_positions = [275, 485, 695]  # 三个检测位置的y起始坐标
        target_y = None
        
        for y_start in y_positions:
            self.cut_pic((690, y_start), (900, y_start + 70), '', 'geti_item_text')
            result = self.analyse_pic_word('geti_item_text', 0)
            print(f"检测道具位置 y={y_start}-{y_start+70}: {result}")
            if "个体值糖豆" in result or "糖豆" in result:
                target_y = y_start + 35  # 取y范围的中间值
                print(f"找到个体值糖豆，y中心坐标: {target_y}")
                break
        
        if target_y is None:
            print("未找到个体值糖豆，取消操作")
            # 点击取消/关闭按钮返回
            self.click(1880, 157)
            self.delay(1)
            return
        
        # 点击对应位置的"使用道具"按钮
        use_btn_y = target_y + 20
        self.click(1805, use_btn_y)
        print(f"点击y={use_btn_y}位置的使用道具按钮")
        self.delay(1)
        
        # 确认使用
        self.click(1200, 840)
        print("确认使用个体值糖豆")
        self.delay(1)
        self.click(1035, 640)
        print("二次确认使用个体值糖豆")
        self.delay(1)
        self.click(1035, 640)
        print("随便点一下关闭消息")
        self.delay(1)
        print("关闭使用道具的界面")
        self.click(1880, 157)
        self.delay(2)

    def kill_game(self):
        """强制停止游戏应用"""
        package = 'com.pock.maichi'
        os.system(self._adb("shell am force-stop %s" % package))
        print("已强制停止游戏进程: %s" % package)
        self.delay(3)

    def restart_game(self):
        """重启游戏：先kill掉应用，再重新启动"""
        print("正在重启游戏...")
        self.kill_game()
        print("游戏已关闭，等待5秒后重新启动...")
        self.delay(5)
        self.start_game()
        # 进入游戏后可能连续弹出多个新技能提示，必须全部取消后再处理签到。
        self.delay(15)
        if not self.dismiss_new_skill_dialogs():
            print("新技能弹窗未清理完成，本次重启后的自动任务暂停")
            return False
        print("游戏重启完成")
        return True

    def dismiss_new_skill_dialogs(self, max_dialogs=20):
        """循环取消登录后出现的新技能弹窗，直到页面不再显示新技能。"""
        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        for dialog_index in range(max_dialogs):
            self.get_screenshot('pic')
            img = Image.open(path)
            dialog_title = self._ocr_region(img, (850, 70, 1600, 260))
            if "新技能" not in dialog_title:
                if dialog_index:
                    print(f"已取消全部新技能弹窗，共处理{dialog_index}个")
                else:
                    print("当前没有新技能弹窗")
                return True

            cancel_buttons = self._find_ocr_text_centers(
                img, (1150, 750, 1600, 1010), "取消"
            )
            if not cancel_buttons:
                print("识别到新技能弹窗，但未识别到取消按钮")
                return False

            self.click(*cancel_buttons[0])
            print(f"已点击第{dialog_index + 1}个新技能弹窗的取消按钮{cancel_buttons[0]}")
            self.delay(1)

        print(f"连续处理{max_dialogs}个新技能弹窗后仍未结束，停止继续点击")
        return False

    def _is_disconnect_restart_period(self, now=None):
        """断线自动重启时段：04-7、14-17、22-24，区间右端不包含。"""
        now = now or datetime.now()
        return (4 <= now.hour < 7
                or 14 <= now.hour < 17
                or 22 <= now.hour < 24)

    def check_and_restart_network_disconnect(self, now=None,
                                             use_current_screenshot=False):
        """处理顶号弹窗；并在指定时段处理网络断开弹窗。"""
        now = now or datetime.now()
        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        if not use_current_screenshot:
            if not self.get_screenshot('pic'):
                return False
        with Image.open(path) as img:
            popup_text = self._ocr_region(img, (700, 300, 1700, 650))
        normalized_text = re.sub(r'\s+', '', popup_text or '')

        other_device_login = (
            "其他设备" in normalized_text
            and ("登陆" in normalized_text or "登录" in normalized_text)
        )
        if other_device_login:
            print(f"{now.strftime('%H:%M:%S')}识别到账号已在其他设备登录，等待1小时后重启游戏")
            self.delay(3600)
            print("等待1小时完成，开始重启游戏重新进入")
            self.restart_game()
            return True

        if not self._is_disconnect_restart_period(now):
            return False

        disconnected = (
            ("网络" in normalized_text and "断开" in normalized_text)
            or ("断开" in normalized_text and "重连" in normalized_text)
        )
        if not disconnected:
            return False

        print(f"{now.strftime('%H:%M:%S')}识别到网络已断开，开始重启游戏重新进入")
        self.restart_game()
        return True

    def _delay_with_disconnect_monitor(self, seconds, interval=30):
        """分段等待；指定时段内若发现断线，重启游戏并提前结束等待。"""
        remaining = seconds
        while remaining > 0:
            wait_seconds = min(interval, remaining)
            self.delay(wait_seconds)
            remaining -= wait_seconds
            if self.check_and_restart_network_disconnect():
                return False
        return True

    def start_game(self):
        """启动游戏应用"""
        os.system(self._adb("shell am start com.pock.maichi/com.entry.MainActivity"))
        self.delay(10)
        for i in range(30):
            self.get_screenshot('pic')
            self.cut_pic((1293, 916), (1431, 973), '', 'start_queding')
            result = self.analyse_pic_word('start_queding', 0)
            if "确定" in result:
                self.click(1367, 947)
                print("识别到确定，点击确定")
                # 登录流程
                self.delay(6)
                self.get_screenshot()
                self.cut_pic((1331, 241), (1627, 315), '', 'login_phone')
                result2 = self.analyse_pic_word('login_phone', 0)
                if "手机登录" in result2:
                    print("识别到手机登录，点账号登录")
                    self.click(923, 281)
                    self.delay(1)
                    self.click(1631, 420)
                    self.delay(2)
                    self.get_screenshot()
                    self.cut_pic((787, 507), (1057, 573), '', 'login_account')
                    result3 = self.analyse_pic_word('login_account', 0)
                    if "189" in result3:
                        print("识别到189账号，选择该账号")
                        self.click(866, 540)
                    else:
                        print("未识别到189账号，选择其他账号")
                        self.click(866, 640)
                    self.delay(3)
                    self.click(897, 484)
                self.delay(5)
                self.click(1210, 955)
                print("点击进入游戏")
                break
            self.delay(10)
        self.delay(10)

    def get_current_time(self):
        now = datetime.now().strftime("%H")
        print(now)

    def select_device(self):
        """选择设备"""
        string = subprocess.Popen('adb devices', shell=True, stdout=subprocess.PIPE)
        totalstring = string.stdout.read()
        totalstring = totalstring.decode('utf-8')
        # print(totalstring)
        # devicelist = re.compile(r'(\w*)\s*device\b').findall(totalstring)
        pattern = r'(\b(?:[0-9]{1,3}(?:\.[0-9]{1,3}){3}(?::[0-9]+)?|[A-Za-z0-9]{8,})\b)\s*device\b'
        devicelist = re.findall(pattern, totalstring)
        devicenum = len(devicelist)
        if devicenum == 0:
            print("当前没有设备连接!")
            return False
        elif devicenum == 1:
            print("当前只有一台设备:%s." % devicelist[0])
            return devicelist[0]
        else:
            print("当前存在多台设备，请选择设备:")
            dictdevice = {}
            for i in range(devicenum):
                string = subprocess.Popen("adb -s %s shell getprop ro.product.device" % devicelist[i], shell=True,
                                          stdout=subprocess.PIPE)
                modestring = string.stdout.read().strip()  # 去除掉自动生成的回车
                battery_level = self.get_ballery_level(devicelist[i])
                print("%s:%s---%s     battery_level: %s" % (i + 1, devicelist[i], modestring, battery_level))
                dictdevice[i + 1] = devicelist[i]
            num = input()
            num = int(num)
            while not num in dictdevice.keys():
                print('请输入正确的数字!')
                num = input()
                num = int(num)
            return dictdevice[num]

    def get_ballery_level(self, deviceid=''):
        battery_info = subprocess.Popen("adb -s %s shell dumpsys battery" % deviceid, shell=True,
                                        stdout=subprocess.PIPE)
        battery_info_string = battery_info.stdout.read()
        battery_info_string = bytes.decode(battery_info_string)
        location = re.search('level:', battery_info_string)
        span = location.span()
        start, end = span
        start = end + 1
        for i in range(5):
            end += 1
            if battery_info_string[end] == "\n":
                break
        battery_level = battery_info_string[start:end]  # 第几个到第几个中间接冒号
        return battery_level

    def start_play(self):
        self.device_id = self.select_device()
        string = subprocess.Popen("adb -s %s shell getprop ro.product.model" % self.device_id, shell=True,
                                  stdout=subprocess.PIPE)
        self.device_model = string.stdout.read().strip()  # 去除掉自动生成的回车
        self.device_model = self.device_model.decode('utf-8')
        print("Input the num to select function! \n" \
              "1 自动 PVP\n" \
              "2 自动 点个体值\n"
              "3 自动 PVP(只打人机)\n"
              "4 自动在线(23:00和4:00重启，定时领体力，12:00-16:00纯人机PVP)\n"
              "6 从数据表搜索并采集Mega形态\n")
        num = input()
        if num == '1':
            self.duizhan_battle(self.device_id, False, True)
        elif num == '2':
            self.add_geti(55)
        elif num == '3':
            self.duizhan_battle(self.device_id, True, True)
        elif num == '4':
            self.auto_online()
        elif num == '6':
            self.collect_pokedex_mega_forms_from_table()

    def claim_mining_rewards(self):
        """领取挂机奖励，并处理快速开矿和奖励确认窗口。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def screenshot():
            if not self.get_screenshot('pic', quiet=True):
                print('挖矿领奖截图失败')
                return None
            return Image.open(path)

        img = screenshot()
        if img is None:
            return False
        buttons = self._find_ocr_text_centers(img, (480, 900, 800, 1040), '一键领取')
        if not buttons:
            print('矿洞页面未识别到一键领取')
            return False
        self.click(*buttons[0])
        print('已点击挖矿一键领取')
        self.delay(2)

        quick_confirmed = False
        reward_confirmed = False
        for attempt in range(6):
            img = screenshot()
            if img is None:
                return False
            quick_buttons = self._find_ocr_text_centers(img, (800, 650, 1150, 820), '确认')
            if quick_buttons and not quick_confirmed:
                self.click(*quick_buttons[0])
                quick_confirmed = True
                print('已确认使用上次开矿设置')
                self.delay(2)
                continue
            # 快速开矿弹窗遮住奖励窗口时，不能点击其背后的确定按钮。
            if quick_buttons:
                print('快速开矿确认窗口尚未关闭')
            else:
                reward_buttons = self._find_ocr_text_centers(img, (950, 820, 1450, 1000), '确定')
                if reward_buttons and not reward_confirmed:
                    self.click(*reward_buttons[0])
                    reward_confirmed = True
                    print('已确认挖矿奖励')
                    self.delay(2)
                    continue
                mine_buttons = self._find_ocr_text_centers(img, (480, 900, 800, 1040), '一键领取')
                if mine_buttons and (not quick_confirmed or reward_confirmed):
                    print('挖矿领奖流程完成' if reward_confirmed else '当前没有可领取的挖矿奖励')
                    return True
            if attempt < 5:
                self.delay(1)
        print('未确认挖矿领奖流程结束，暂不开始抢矿')
        return False

    def _mining_win_rates(self, img):
        """读取搜索列表中可见行的胜率和纵坐标。"""
        box = (1600, 250, 1760, 835)
        region = img.convert('RGB').crop(box)
        region = region.resize((region.width * 2, region.height * 2), Image.Resampling.LANCZOS)
        result = self.ocr.ocr(np.array(region))
        rows = []
        if not result or not result[0]:
            print('抢矿胜率OCR未识别到文字')
            return rows
        for points, (text, confidence) in result[0]:
            normalized = re.sub(r'\s+', '', text or '')
            if confidence < 0.7 or not re.fullmatch(r'\d+(?:\.\d+)?%', normalized):
                continue
            y = int(sum(point[1] for point in points) / len(points) / 2 + box[1])
            if 300 <= y <= 820:
                rows.append((y, normalized == '100%'))
        return sorted(rows)

    def _mining_energy(self, img):
        text = self._ocr_region(img, (500, 860, 800, 950)) or ''
        match = re.search(r'(\d+)\s*[/／]\s*(\d+)', text)
        if not match:
            return None
        used, total = map(int, match.groups())
        return used, total

    def _mining_checked(self, img, y):
        region = np.array(img.convert('RGB').crop((1770, y - 35, 1860, y + 35)))
        r, g, b = region[:, :, 0], region[:, :, 1], region[:, :, 2]
        green_count = int(np.count_nonzero((g > 120) & (g > r * 1.25) & (g > b * 1.2)))
        checked = green_count >= 25
        return checked

    def _mining_checkbox_rows(self, img):
        """定位完整显示的白色勾选框，用于检查胜率是否漏识别。"""
        region = np.array(img.convert('RGB').crop((1760, 250, 1870, 840)))
        hsv = cv2.cvtColor(region, cv2.COLOR_RGB2HSV)
        mask = cv2.inRange(hsv, np.array([0, 0, 200]), np.array([179, 70, 255]))
        count, _, stats, centers = cv2.connectedComponentsWithStats(mask)
        rows = sorted(
            int(centers[index][1] + 250)
            for index in range(1, count)
            if 45 <= stats[index][2] <= 80 and 45 <= stats[index][3] <= 80
            and stats[index][4] >= 1000
        )
        return rows

    def _mining_selectable_rows(self, img, rows, boxes):
        """将胜率与勾选框逐行对应，明确结束的无框行安全跳过。"""
        selectable = []
        remaining_boxes = list(boxes)
        for y, guaranteed in rows:
            matches = [box_y for box_y in remaining_boxes if abs(y - box_y) <= 25]
            if matches:
                box_y = min(matches, key=lambda item: abs(item - y))
                remaining_boxes.remove(box_y)
                selectable.append((y, guaranteed))
                continue
            status = self._ocr_region(img, (1380, y - 40, 1600, y + 40)) or ''
            if '开采结束' not in re.sub(r'\s+', '', status):
                print(f'胜率行y={y}既无勾选框，也未确认开采结束: {status}')
                return None
        if remaining_boxes:
            print(f'存在未识别胜率的勾选框: {remaining_boxes}')
            return None
        return selectable

    def _verify_mining_selection(self, screenshot, y, previous_energy):
        """等待勾选状态与能量稳定；异常或无法确认时返回False。"""
        last_energy = None
        stable_same = 0
        for attempt in range(3):
            updated = screenshot()
            if updated is None:
                return False
            energy = self._mining_energy(updated)
            checked = self._mining_checked(updated, y)
            if energy is not None:
                if checked and energy[0] > previous_energy[0]:
                    return True
                if checked and energy[0] == previous_energy[0]:
                    stable_same = stable_same + 1 if energy == last_energy else 1
                    if stable_same >= 2:
                        return True
                else:
                    stable_same = 0
            else:
                stable_same = 0
            last_energy = energy
            if attempt < 2:
                self.delay(2)
        if (last_energy is not None
                and last_energy[0] == previous_energy[0] and not checked):
            print('该矿未能勾选，可能剩余能量不足，跳过该行')
            return True
        print('勾选状态或能量变化无法确认，停止抢矿')
        return False

    def _find_mining_robbery_button(self, img, box):
        """放大限定按钮区域后定位一键抢夺，允许OCR漏识别首字。"""
        region = img.convert('RGB').crop(box)
        region = region.resize((region.width * 2, region.height * 2), Image.Resampling.LANCZOS)
        try:
            result = self.ocr.ocr(np.array(region))
        except Exception as e:
            print(f'抢矿按钮OCR异常: {e}')
            return []
        if not result or not result[0]:
            return []
        positions = []
        for points, (text, confidence) in result[0]:
            normalized = re.sub(r'\s+', '', text or '')
            if confidence < 0.7 or not ('一键抢夺' in normalized or '键抢夺' in normalized):
                continue
            x = int(sum(point[0] for point in points) / len(points) / 2 + box[0])
            y = int(sum(point[1] for point in points) / len(points) / 2 + box[1])
            positions.append((x, y))
        return positions

    def auto_mine_robbery(self):
        """进入矿洞并抢夺明确显示100%胜率的矿。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def shot(reason='读取页面'):
            if not self.get_screenshot('pic', quiet=True):
                print(f'抢矿截图失败：{reason}')
                return None
            return Image.open(path)

        def click_word(img, box, word):
            if word == '一键抢夺':
                positions = self._find_mining_robbery_button(img, box)
            else:
                positions = self._find_ocr_text_centers(img, box, word)
            if not positions:
                print(f'挖矿页面未识别到{word}')
                return False
            self.click(*positions[0])
            print(f'已点击{word}')
            return True

        # 向左滑动地图，让视野到达地图最右端。
        print('正在前往挖矿入口')
        for _ in range(4):
            self.swipe_custom(1900, 500, 500, 500, 300)
            self.delay(1)
        img = shot()
        if img is None or not click_word(img, (300, 350, 1000, 800), '挖矿'):
            return False
        self.delay(5)
        if not self.claim_mining_rewards():
            return False
        for round_index in range(30):
            print(f'开始第{round_index + 1}轮抢矿')
            img = shot('读取矿洞当前体力')
            if img is None:
                return False
            text = self._ocr_region(img, (1080, 0, 1320, 90)) or ''
            match = re.search(r'(\d+)\s*[/／]\s*(\d+)', text)
            if not match:
                print(f'无法识别矿洞体力: {text}')
                return False
            stamina = int(match.group(1))
            print(f'矿洞剩余体力: {stamina}/{match.group(2)}')
            if stamina <= 5:
                print('抢矿结束：矿洞体力不超过5点，准备退出挖矿界面')
                self.click(2095, 45)
                print('已点击矿洞右上角关闭按钮(2095, 45)')
                self.delay(5)
                return True
            if not click_word(img, (1850, 910, 2130, 1040), '一键抢夺'):
                return False
            self.delay(5)
            for search_index in range(10):
                print(f'检查第{search_index + 1}次搜索结果')
                bottom_reached = False
                for page in range(12):
                    img = shot(f'第{page + 1}屏：识别胜率、勾选框和能量')
                    if img is None:
                        return False
                    rows = self._mining_win_rates(img)
                    energy = self._mining_energy(img)
                    boxes = self._mining_checkbox_rows(img)
                    if not rows or energy is None:
                        print('无法可靠识别抢矿胜率或能量，停止操作')
                        return False
                    selectable_rows = self._mining_selectable_rows(img, rows, boxes)
                    if selectable_rows is None:
                        return False
                    print(f'第{page + 1}屏：{sum(guaranteed for _, guaranteed in selectable_rows)}个可抢矿位，已选消耗{energy[0]}/{stamina}')
                    if page == 0 and energy[0] == 0 and not any(
                            guaranteed for _, guaranteed in rows):
                        # 列表按胜率降序排列，首屏没有100%则后续也不会有。
                        after = img
                        bottom_reached = True
                        print('首屏没有100%胜率矿位，列表按胜率降序排列，直接重新搜索')
                        break
                    if 0 < energy[0] <= stamina and stamina - energy[0] < 2:
                        visible_checked = [(y, guaranteed) for y, guaranteed in selectable_rows
                                           if self._mining_checked(img, y)]
                        if any(not guaranteed for _, guaranteed in visible_checked):
                            print('本屏存在已勾选的非100%矿位，不直接提交')
                            return False
                        if visible_checked:
                            after = img
                            bottom_reached = True
                            print(f'已选消耗{energy[0]}，剩余体力{stamina - energy[0]}不足2点，直接提交抢夺')
                            break
                    for y, guaranteed in selectable_rows:
                        img = shot(f'检查矿位y={y}的勾选状态及当前消耗')
                        if img is None:
                            return False
                        energy = self._mining_energy(img)
                        if energy is None:
                            return False
                        checked = self._mining_checked(img, y)
                        if energy[0] > stamina:
                            print(f'选择消耗{energy[0]}超过当前体力{stamina}，停止抢矿')
                            return False
                        if checked and not guaranteed:
                            print(f'取消非100%矿位y={y}的勾选')
                            self.click(1815, y)
                            self.delay(1)
                            updated = shot(f'确认矿位y={y}已取消勾选')
                            if (updated is None or self._mining_checked(updated, y)
                                    or self._mining_energy(updated) is None):
                                print('未能确认取消非100%胜率的勾选')
                                return False
                        elif guaranteed and not checked and energy[0] < stamina:
                            self.click(1815, y)
                            self.delay(1)
                            if not self._verify_mining_selection(lambda: shot(f'确认矿位y={y}勾选及能量'), y, energy):
                                return False
                            updated = shot(f'复核矿位y={y}勾选后的消耗')
                            new_energy = self._mining_energy(updated) if updated is not None else None
                            if new_energy is None:
                                print('勾选后无法确认实际消耗')
                                return False
                            selected = self._mining_checked(updated, y)
                            if selected:
                                print(f'已勾选100%矿位，当前消耗{new_energy[0]}/{stamina}')
                            if new_energy[0] > stamina:
                                if not selected:
                                    print('消耗超出体力但该行未勾选，停止抢矿')
                                    return False
                                print(f'选择消耗{new_energy[0]}超过当前体力{stamina}，取消该行')
                                self.click(1815, y)
                                self.delay(1)
                                updated = shot(f'确认超额矿位y={y}已撤销')
                                restored = self._mining_energy(updated) if updated is not None else None
                                if (restored is None or restored[0] > stamina
                                        or self._mining_checked(updated, y)):
                                    print('无法确认超额勾选已撤销，停止抢矿')
                                    return False
                            elif (selected
                                  and new_energy[0] > 0
                                  and stamina - new_energy[0] < 2):
                                # 仍检查本屏其他可见的低胜率矿未被预先勾选。
                                if any(not is_guaranteed and self._mining_checked(updated, other_y)
                                       for other_y, is_guaranteed in selectable_rows):
                                    print('本屏存在已勾选的非100%矿位，不直接提交')
                                    return False
                                after = updated
                                bottom_reached = True
                                print(f'已选消耗{new_energy[0]}，剩余体力{stamina - new_energy[0]}不足2点，直接提交抢夺')
                                break
                    if bottom_reached:
                        break
                    if any(not guaranteed for _, guaranteed in rows):
                        # 列表按胜率降序，出现低于100%的行后，下方不可能再有100%。
                        after = shot(f'第{page + 1}屏已出现非100%胜率，确认当前选择')
                        if after is None:
                            return False
                        bottom_reached = True
                        print('列表已出现低于100%的胜率，后续行无需上滑检查')
                        break
                    before = shot(f'第{page + 1}屏上滑前，保存列表用于到底判定')
                    if before is None:
                        return False
                    # 截取列表纹理比较，确认上滑后是否已到末尾。
                    old = np.array(before.convert('RGB').crop((500, 255, 1900, 840)))
                    self.swipe_custom(1550, 760, 1550, 460, 1000)
                    print('上滑查看下方矿位')
                    self.delay(2)
                    after = shot(f'第{page + 1}屏上滑后，比较列表变化')
                    if after is None:
                        return False
                    new = np.array(after.convert('RGB').crop((500, 255, 1900, 840)))
                    difference = np.mean(np.abs(old.astype(np.int16) - new.astype(np.int16)))
                    if difference < 1.0:
                        print('抢矿搜索列表已到底')
                        bottom_reached = True
                        break
                if not bottom_reached:
                    print('未能确认搜索列表已经到底，停止操作')
                    return False
                energy = self._mining_energy(after)
                if energy is None:
                    return False
                if energy[0] > stamina:
                    print(f'抢夺消耗{energy[0]}超过当前体力{stamina}，停止操作')
                    return False
                if energy[0] > 0:
                    print(f'列表遍历完成：已选消耗{energy[0]}，当前体力{stamina}，准备提交抢夺')
                    if not click_word(after, (1250, 850, 1550, 970), '一键抢夺'):
                        return False
                    self.delay(5)
                    img = shot('识别抢矿结果确认按钮')
                    if img is None or not click_word(img, (1000, 850, 1400, 1020), '确认'):
                        return False
                    self.delay(2)
                    img = shot('识别抢矿奖励确定按钮')
                    if img is None or not click_word(img, (1000, 820, 1400, 1010), '确定'):
                        return False
                    self.delay(5)
                    break
                if search_index == 9:
                    print('连续10次未找到100%胜率矿，停止搜索')
                    return False
                print('本次搜索没有勾选任何矿位，准备重新搜索')
                if not click_word(after, (900, 850, 1200, 970), '重新搜索'):
                    return False
                self.delay(5)
            else:
                return False
        print('达到本次抢矿轮数上限，停止操作')
        return False

    def complete_tianwang_tavern(self):
        """从主界面进入天王酒馆，选择难度四并一键完成。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def screenshot():
            if not self.get_screenshot('pic'):
                return None
            return Image.open(path)

        def click_text(img, box, text):
            positions = self._find_ocr_text_centers(img, box, text)
            if not positions:
                print(f"未识别到{text}，停止天王酒馆流程")
                return False
            self.click(*positions[0])
            print(f"已点击{text}: {positions[0]}")
            return True

        # 向右快速滑动，将主界面移动到最左侧。
        self.swipe_custom(500, 500, 1900, 500, 300)
        self.delay(2)
        img = screenshot()
        if img is None or not click_text(img, (700, 850, 1150, 1030), '天王酒吧'):
            return False
        self.delay(5)
        self.click(922, 503)
        self.delay(2)
        img = screenshot()
        if img is None:
            return False
        count_text = self._ocr_region(img, (380, 720, 650, 810))
        match = re.search(r'(\d+)\s*[/／]\s*(\d+)', count_text or '')
        if not match:
            print(f"未能识别天王助力剩余次数: {count_text}，停止操作")
            return False
        remaining = int(match.group(1))
        print(f"天王助力剩余次数: {remaining}/{match.group(2)}")
        if remaining == 0:
            self.click(2045, 170)
            self.delay(2)
            self.click(2085, 70)
            self.delay(5)
            return True
        if not click_text(img, (300, 860, 700, 1000), '天王助力'):
            return False
        self.delay(2)
        # 页面初始第二行为精灵联盟试炼，检查该行的剩余次数后再滑动。
        img = screenshot()
        if img is None:
            return False
        trial_count_text = self._ocr_region(img, (1650, 590, 1890, 680)) or ''
        trial_match = re.search(r'(\d+)\s*[/／]\s*(\d+)', trial_count_text)
        if not trial_match:
            print(f'未能识别精灵联盟试炼剩余次数: {trial_count_text}，停止操作')
            return False
        print(f'精灵联盟试炼剩余次数: {trial_match.group(1)}/{trial_match.group(2)}')
        if int(trial_match.group(1)) == 0:
            self.click(2045, 170)
            self.delay(2)
            print('精灵联盟试炼次数已用完，继续天王挑战')
            return self._complete_tavern_challenges()
        # 在剩余次数一列上滑，使难度六的下拉菜单有足够显示空间。
        self.swipe_custom(1850, 650, 1850, 425, 1000)
        self.delay(2)
        img = screenshot()
        if img is None or not click_text(img, (1400, 280, 1650, 600), '难度六'):
            return False
        self.delay(1)
        img = screenshot()
        if img is None or not click_text(img, (1430, 430, 1650, 700), '难度四'):
            return False
        self.delay(1)
        img = screenshot()
        if img is None or not click_text(img, (1200, 820, 1580, 960), '一键完成'):
            return False
        self.delay(2)
        img = screenshot()
        if img is None or not click_text(img, (850, 550, 1200, 700), '确定'):
            return False
        self.delay(5)
        img = screenshot()
        if img is None or not click_text(img, (1200, 820, 1580, 960), '确定'):
            return False
        self.delay(2)
        self.click(2045, 170)
        self.delay(2)
        return self._complete_tavern_challenges()

    def _complete_tavern_challenges(self):
        """切换天王并逐次挑战，确认奖励后以剩余次数决定是否继续。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def screenshot():
            if not self.get_screenshot('pic'):
                return None
            return Image.open(path)

        def find(img, box, text):
            return self._find_ocr_text_centers(img, box, text)

        for _ in range(6):
            self.click(305, 538)
            self.delay(1)
        previous_remaining = None
        while True:
            img = screenshot()
            if img is None:
                return False
            count_text = self._ocr_region(img, (380, 720, 650, 810)) or ''
            match = re.search(r'(\d+)\s*[/／]\s*(\d+)', count_text)
            if not match:
                print(f'未识别到天王挑战剩余次数: {count_text}')
                return False
            remaining = int(match.group(1))
            print(f'天王挑战剩余次数: {remaining}/{match.group(2)}')
            if previous_remaining is not None and remaining >= previous_remaining:
                print('挑战后剩余次数未减少，停止重复挑战')
                return False
            if remaining == 0:
                self.click(2045, 170)
                self.delay(2)
                self.click(2085, 70)
                self.delay(5)
                print('天王挑战完成，已退出酒馆')
                return True
            previous_remaining = remaining
            buttons = find(img, (1170, 790, 1430, 920), '挑战')
            if not buttons:
                print('未识别到天王挑战按钮')
                return False
            self.click(*buttons[0])
            self.delay(5)
            img = screenshot()
            if img is None:
                return False
            buttons = find(img, (1750, 180, 2050, 350), '确定')
            if not buttons:
                print('未识别到出战精灵确认按钮')
                return False
            self.click(*buttons[0])
            self.delay(30)
            img = screenshot()
            if img is None:
                return False
            reward_box = (950, 820, 1450, 1000)
            rewards = find(img, reward_box, '确定')
            if not rewards:
                auto = find(img, (1900, 0, 2150, 180), '自动')
                if not auto:
                    print('未识别到奖励弹窗或战斗中的自动按钮')
                    return False
                self.click(*auto[0])
                print('已点击自动战斗')
                self.delay(20)
                img = screenshot()
                if img is None:
                    return False
                rewards = find(img, reward_box, '确定')
            if not rewards:
                print('等待战斗后未识别到奖励确定按钮')
                return False
            self.click(*rewards[0])
            print('已确认天王挑战奖励')
            self.delay(2)

    def enter_kings_road(self):
        """从主界面滑动查找并打开王者之路。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')
        self.swipe_custom(500, 500, 1900, 500, 300)
        self.delay(2)
        for index in range(16):
            if not self.get_screenshot('pic'):
                print('王者之路截图失败')
                return False
            img = Image.open(path)
            entrances = self._find_ocr_text_centers(
                img, (250, 450, 2100, 700), '王者之路'
            )
            if entrances:
                text_x, text_y = entrances[0]
                self.click(text_x, text_y - 80)
                self.delay(5)
                print(f'识别到王者之路文字{entrances[0]}，已点击其上方建筑')
                return True
            if index < 15:
                self.swipe_custom(1100, 460, 900, 460, 800)
                self.delay(1)
        print('未找到王者之路入口')
        return False

    def complete_kings_road(self):
        """每日王者之路：重置、使用十五层通关券并领取奖励。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def screenshot():
            if not self.get_screenshot('pic'):
                print('王者之路截图失败')
                return None
            return Image.open(path)

        def click_text(img, box, text):
            positions = self._find_ocr_text_centers(img, box, text)
            if not positions:
                print(f'王者之路未识别到{text}，停止流程')
                return False
            self.click(*positions[0])
            print(f'已点击{text}: {positions[0]}')
            return True

        if not self.enter_kings_road():
            return False
        img = screenshot()
        if img is None:
            return False
        count_text = self._ocr_region(img, (1000, 895, 1400, 995)) or ''
        match = re.search(r'剩余次数\s*[:：]?\s*(\d+)', count_text)
        if not match:
            print(f'无法识别王者之路今日剩余次数: {count_text}')
            return False
        remaining = int(match.group(1))
        print(f'王者之路今日剩余次数: {remaining}')
        if remaining == 0:
            self.click(2010, 85)
            self.delay(5)
            print('王者之路今日剩余次数为0，按已完成处理')
            return True

        def step(box, text, wait):
            img = screenshot()
            if img is None or not click_text(img, box, text):
                return False
            self.delay(wait)
            return True

        confirm_box = (850, 520, 1150, 720)
        if not step((1750, 880, 2070, 1010), '重新开始', 2):
            return False
        if not step(confirm_box, '确定', 10):
            return False
        if not step((650, 880, 950, 1010), '通关券', 2):
            return False
        # 限定第一行，避免使用下面的五层或十层通关券。
        if not step((1650, 230, 1900, 370), '使用', 2):
            return False
        if not step(confirm_box, '确定', 0):
            return False
        # 通关结算可能因连接延迟超过6秒；最多等待30秒，不重复使用通关券。
        for attempt in range(6):
            self.delay(5)
            img = screenshot()
            if img is None:
                return False
            positions = self._find_ocr_text_centers(
                img, (1400, 880, 1750, 1010), '一键领取'
            )
            if positions:
                self.click(*positions[0])
                print(f'已点击一键领取: {positions[0]}')
                self.delay(2)
                break
            print(f'等待王者之路通关结算，已等待{(attempt + 1) * 5}秒')
        else:
            print('等待30秒仍未识别到一键领取，停止王者之路流程')
            return False
        if not step(confirm_box, '确定', 10):
            return False
        reward_box = (1000, 820, 1550, 1000)
        if not step(reward_box, '确定', 2):
            return False
        img = screenshot()
        if img is None:
            return False
        # 第二个奖励弹窗不一定出现；只在检测到确定按钮时点击。
        extra_confirm = self._find_ocr_text_centers(img, reward_box, '确定')
        if extra_confirm:
            self.click(*extra_confirm[0])
            self.delay(2)
            img = screenshot()
            if img is None:
                return False
        title = self._ocr_region(img, (480, 25, 800, 140)) or ''
        if '王者之路' not in title:
            print('未确认返回王者之路页面，停止流程')
            return False
        self.click(2010, 85)
        self.delay(5)
        print('王者之路任务完成，已退出')
        return True

    def _town_resource_marker(self, img, box, color):
        """在限定区域寻找小镇红色资源或绿色收获提示。"""
        x1, y1, x2, y2 = box
        rgb = np.array(img.convert('RGB').crop(box))
        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        if color == 'green':
            mask = (r > 110) & (r < 145) & (g > 205) & (g < 240) & (b > 65) & (b < 110)
        else:
            mask = (r > 220) & (g > 80) & (g < 175) & (b > 80) & (b < 180)
        count, _, stats, centers = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
        candidates = [i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] >= 1000]
        if not candidates:
            return None
        index = max(candidates, key=lambda i: stats[i, cv2.CC_STAT_AREA])
        return (x1 + int(centers[index][0]), y1 + int(centers[index][1]))

    def inspect_friend_town(self):
        """收取小镇资源，收获后重新开始放牧和捕鱼。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def shot():
            if not self.get_screenshot('pic'):
                print('好友小镇截图失败')
                return None
            return Image.open(path)

        def click_text(img, box, word, offset_y=0):
            positions = self._find_ocr_text_centers(img, box, word)
            if not positions:
                print(f'好友小镇未识别到“{word}”')
                return False
            x, y = positions[0]
            self.click(x, y + offset_y)
            print(f'已点击{word}')
            return True

        def dismiss_harvest(img, required=False):
            message = self._ocr_region(img, (850, 900, 1550, 1020)) or ''
            if '点击任意' in message and '确定' in message:
                self.click(1200, 950)
                print('已关闭小镇收获窗口')
                self.delay(2)
                return shot()
            if required:
                print(f'未识别到小镇收获窗口: {message}')
                return None
            return img

        self.swipe_custom(300, 600, 2100, 600, 100)
        self.delay(2)
        img = shot()
        if img is None or not click_text(img, (1200, 450, 1600, 650), '精灵游乐场', -50):
            return False
        self.delay(5)
        img = shot()
        if img is None or not click_text(img, (250, 750, 600, 950), '好友小镇', -80):
            return False
        self.delay(5)
        print('向左、向下滑动，前往小镇伐木场区域')
        for _ in range(3):
            self.swipe_custom(1950, 500, 400, 500, 400)
            self.delay(1)
            self.swipe_custom(1100, 250, 1100, 850, 400)
            self.delay(1)
        img = shot()
        if img is None or not self._find_ocr_text_centers(img, (1350, 550, 1800, 750), '伐木场'):
            print('未确认到达小镇伐木场区域')
            return False
        for name, position in [('木材', (1590, 280)), ('石头', (1825, 820))]:
            self.click(*position)
            print(f'已点击小镇{name}图标位置')
            self.delay(2)
            img = shot()
            if img is None:
                return False
            img = dismiss_harvest(img)
            if img is None:
                return False

        print('向右滑动，前往牧场和钓鱼馆区域')
        for _ in range(3):
            self.swipe_custom(400, 500, 1950, 500, 400)
            self.delay(1)
        img = shot()
        if img is None:
            return False
        if (not self._find_ocr_text_centers(img, (1050, 750, 1450, 900), '牧场')
                or not self._find_ocr_text_centers(img, (350, 950, 750, 1080), '钓鱼馆')):
            print('未确认到达牧场和钓鱼馆区域')
            return False

        for name, marker_box, building, menu_box, action in [
            ('牧场', (1100, 330, 1450, 600), (1260, 690), (1250, 650, 1550, 850), '放牧'),
            ('钓鱼馆', (440, 620, 720, 850), (570, 820), (700, 900, 950, 1050), '开始捕鱼'),
        ]:
            marker = self._town_resource_marker(img, marker_box, 'green')
            if marker is None:
                print(f'{name}暂无可收获提示')
                continue
            self.click(*marker)
            print(f'已收获{name}')
            self.delay(2)
            img = shot()
            if img is None:
                return False
            img = dismiss_harvest(img, required=True)
            if img is None:
                return False
            self.click(*building)
            self.delay(2)
            img = shot()
            if img is None or not click_text(img, menu_box, action):
                return False
            self.delay(2)
            img = shot()
            if img is None:
                return False
            if name == '牧场':
                if not self._find_ocr_text_centers(img, (1800, 930, 2100, 1050), '放牧'):
                    print('未识别到放牧设置页面')
                    return False
                for _ in range(4):
                    self.click(1825, 990)
                    self.delay(0.5)
                if not click_text(img, (1800, 930, 2100, 1050), '放牧'):
                    return False
            else:
                if not self._find_ocr_text_centers(img, (700, 820, 1100, 950), '开始捕鱼'):
                    print('未识别到捕鱼设置页面')
                    return False
                self.swipe_custom(1650, 737, 1650, 737, 5000)
                self.delay(1)
                img = shot()
                if img is None or not click_text(img, (700, 820, 1100, 950), '开始捕鱼'):
                    return False
            self.delay(2)
            img = shot()
            if img is None:
                return False

        if (not self._find_ocr_text_centers(img, (1050, 750, 1450, 900), '牧场')
                or not self._find_ocr_text_centers(img, (350, 950, 750, 1080), '钓鱼馆')):
            print('未确认返回小镇场景')
            return False
        self.click(2100, 55)
        self.delay(5)
        img = shot()
        if img is None or not self._find_ocr_text_centers(img, (250, 750, 600, 950), '好友小镇'):
            print('未确认返回精灵游乐场')
            return False
        self.click(2090, 65)
        self.delay(5)
        print('好友小镇巡检完成，已返回主界面')
        return True

    def complete_daily_temple(self, progress, save):
        """每天挑战一次全能考验，重试时按挑战次数变化避免重复出战。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def shot():
            if not self.get_screenshot('pic'):
                return None
            with Image.open(path) as img:
                return img.convert('RGB')

        def find(img, box, word):
            return self._find_ocr_text_centers(img, box, word) if img is not None else []

        def tap(img, box, word, wait=2, dy=0):
            buttons = find(img, box, word)
            if not buttons:
                print(f'神殿未识别到“{word}”')
                return False
            x, y = buttons[0]
            self.click(x, y + dy)
            print(f'神殿已点击“{word}”')
            self.delay(wait)
            return True

        temple = (1040, 685, 1380, 830)
        trial = (1310, 490, 1680, 605)
        challenge = (1100, 780, 1410, 920)
        self.swipe_custom(300, 600, 2100, 600, 100)
        self.delay(2)
        if not tap(shot(), (400, 730, 700, 860), '挑战神殿', 5, -85):
            return False
        img = shot()
        if not find(img, temple, '奇迹神殿'):
            return False
        counter = self._ocr_region(img, (780, 180, 1210, 280))
        match = re.search(r'(\d+)\s*/\s*(\d+)', counter)
        if not match or not 0 <= int(match[1]) <= int(match[2]) or int(match[2]) == 0:
            print('无法确认神殿剩余次数')
            return False
        remaining = int(match[1])
        if remaining == 0 or remaining < progress.get('temple_before', remaining):
            print('神殿次数已用完或本次挑战已消耗次数，退出神殿')
            self.click(2073, 85)
            self.delay(5)
            return True

        if not tap(img, temple, '奇迹神殿', dy=-90):
            return False
        if not tap(shot(), trial, '全能考验', dy=-65):
            return False
        if not tap(shot(), challenge, '挑战'):
            return False
        confirm = find(shot(), (1750, 180, 2050, 350), '确定')
        if not confirm:
            print('神殿未识别到出战精灵确认按钮')
            return False
        progress['temple_before'] = remaining
        save()
        self.click(*confirm[0])
        print('已确认神殿出战，等待15秒')
        self.delay(15)
        auto_started = False
        for _ in range(13):
            img = shot()
            if find(img, (950, 145, 1430, 290), '最终得分'):
                if not tap(img, (1020, 750, 1380, 925), '确定'):
                    self.delay(2)
                    continue
                break
            if not auto_started:
                auto = find(img, (1900, 0, 2150, 180), '自动')
                if auto:
                    self.click(*auto[0])
                    print('已开启神殿自动战斗')
                    auto_started = True
            self.delay(5)
        else:
            print('等待神殿结算超时')
            return False

        for box, word in ((challenge, '挑战'), (trial, '全能考验'), (temple, '奇迹神殿')):
            if not find(shot(), box, word):
                print(f'未确认返回“{word}”所在页面')
                return False
            self.click(2073, 85)
            self.delay(5 if word == '奇迹神殿' else 2)
        print('已领取全能考验奖励并退出神殿')
        return True

    @staticmethod
    def _guild_team_state(img):
        """区分空阵容的绿色加号和已选阵容的首个头像。"""
        r, g, b = np.asarray(img.crop((1020, 765, 1100, 845)).convert('RGB')).T
        if np.count_nonzero((g > 165) & (r < 175) & (b < 105)) > 500:
            return 'empty'
        first = np.asarray(img.crop((540, 750, 685, 895)).convert('RGB'))
        if np.count_nonzero(first[:, :, 0] > 175) > 1500:
            return 'selected'
        return 'unknown'

    def _guild_left_tasks(self, shot, progress, save):
        """每项只发起一次，避免后续页面异常导致重试时重复消耗次数。"""
        def find(img, box, word):
            return self._find_ocr_text_centers(img, box, word) if img is not None else []

        def tap(img, box, word, wait=2, dy=0):
            buttons = find(img, box, word)
            if not buttons:
                print(f'公会未识别到“{word}”')
                return False
            x, y = buttons[0]
            self.click(x, y + dy)
            print(f'已点击{word}')
            self.delay(wait)
            return True

        def left_map():
            for _ in range(4):
                self.swipe_custom(500, 500, 1900, 500, 300)
                self.delay(1)
            return shot()

        def record(key):
            progress[key] = True
            save()

        if not progress.get('guild_beast_started'):
            if not tap(left_map(), (1320, 420, 1700, 550), '神兽守护', dy=-65):
                return False
            training = (660, 800, 970, 950)
            img = shot()
            if not find(img, training, '挑战训练'):
                return False
            remaining = self._ocr_region(img, (425, 935, 940, 1015))
            if re.search(r'(?<!\d)0\s*/\s*\d+', remaining):
                print('今日神兽训练次数已用完')
                record('guild_beast_started')
            else:
                if not tap(img, training, '挑战训练'):
                    return False
                if not tap(shot(), (850, 785, 1180, 955), '挑战神兽', wait=0):
                    return False
                record('guild_beast_started')
                self.delay(10)
                reward = (950, 820, 1450, 1000)
                img = shot()
                for _ in range(6):
                    if find(img, reward, '确定'):
                        break
                    auto = find(img, (1900, 0, 2150, 180), '自动')
                    if auto:
                        self.click(*auto[0])
                        print('已开启神兽挑战自动战斗')
                        self.delay(20)
                        img = shot()
                        break
                    self.delay(2)
                    img = shot()
                if not tap(img, reward, '确定'):
                    return False
                if not find(shot(), training, '挑战训练'):
                    return False
            self.click(2015, 85)
            self.delay(2)

        if progress.get('guild_adventure_started'):
            return True
        if not tap(left_map(), (350, 550, 700, 690), '公会冒险', dy=-75):
            return False
        if not tap(shot(), (760, 720, 1110, 860), '公会冒险', wait=5, dy=-100):
            return False

        def cities(img):
            return (find(img, (780, 380, 1070, 465), '冠军之路')
                    or find(img, (515, 510, 810, 600), '常磐市'))

        city = cities(shot())
        if not city:
            print('公会冒险未识别到冠军之路或常磐市')
            return False
        x, y = city[0]
        self.click(x, y-50)
        self.delay(2)
        start = (1520, 906, 1830, 1040)
        img = shot()
        if not find(img, start, '进行冒险'):
            return False
        if self._guild_team_state(img) == 'empty':
            self.click(1060, 806)
            self.delay(2)
            confirm = (1740, 160, 2070, 350)
            if not find(shot(), confirm, '确定'):
                return False
            self.click(1671, 489)
            self.delay(1)
            if not tap(shot(), confirm, '确定'):
                return False
            img = shot()
            if img is not None and '当天不可更改' in self._ocr_region(img, (760, 370, 1650, 550)):
                if not tap(img, (850, 530, 1170, 740), '确定'):
                    return False
                img = shot()
        if img is None or self._guild_team_state(img) != 'selected':
            print('未确认公会冒险出战精灵')
            return False
        if not tap(img, start, '进行冒险', wait=0):
            return False
        record('guild_adventure_started')
        self.delay(5)
        # 详情、地图和玩法选择页可能自动收起，逐层确认后关闭。
        for _ in range(5):
            img = shot()
            if find(img, start, '进行冒险'):
                self.click(2086, 55)
            elif find(img, (940, 20, 1460, 175), '公会冒险玩法'):
                self.click(2010, 120)
            elif find(img, (1850, 930, 2050, 1070), '占领奖励'):
                return True
            elif cities(img):
                self.click(2086, 60)
            else:
                print('等待公会冒险页面返回')
            self.delay(2)
        return False

    @staticmethod
    def _guild_spring_due(progress, hour):
        return hour >= 6 and (not progress.get('guild_spring_checked') or (
            hour >= 22 and progress.get('guild_essence_count', 0) < 3
            and not progress.get('guild_spring_evening')))

    def _collect_guild_essence(self, shot, progress, save):
        """逐屏查找蓝色领取按钮，已领取、已领完均不可点击。"""
        previous = None
        unchanged = 0
        for _ in range(60):
            img = shot()
            if img is None or not self._find_ocr_text_centers(img, (960, 40, 1370, 190), '温泉精华'):
                print('未确认温泉精华列表')
                return False
            count = progress.get('guild_essence_count', 0)
            if count >= 3:
                break
            buttons = self._find_ocr_text_centers(img, (1490, 265, 1810, 713), '领取', exact=True)
            for x, y in sorted(buttons, key=lambda p: p[1]):
                r, g, b = np.asarray(img.crop((x-95, y-30, x+95, y+30)).convert('RGB')).T
                if ((r < 125) & (g > 145) & (b > 205)).mean() < 0.25:
                    continue
                self.click(x, y)
                for _ in range(3):
                    self.delay(2)
                    reward = shot()
                    if reward is None:
                        continue
                    confirm = self._find_ocr_text_centers(reward, (990, 825, 1400, 995), '确定', exact=True)
                    if confirm:
                        self.click(*confirm[0])
                        break
                else:
                    print('未确认温泉精华奖励，停止本次领取')
                    return False
                progress['guild_essence_count'] = count + 1
                save()
                print(f'今日已领取温泉精华 {count+1}/3 次')
                self.delay(2)
                previous, unchanged = None, 0
                break
            else:
                # 比较列表本身，排除温泉背景动画和顶部精华总量。
                rows = np.asarray(img.crop((610, 270, 1790, 710)).convert('L'), dtype=np.int16)
                if previous is not None and np.mean(np.abs(rows - previous)) < 1.5:
                    unchanged += 1
                    if unchanged >= 2:
                        print(f'温泉精华列表已到底，今日已领取 {count}/3 次')
                        break
                else:
                    unchanged = 0
                previous = rows
                self.swipe_custom(1200, 660, 1200, 395, 800)
                self.delay(2)
        else:
            print('温泉精华列表未确认到底')
            return False
        self.click(1792, 138)
        self.delay(2)
        return True

    def _guild_spring(self, shot, progress, save):
        """领取昨日孵化的精灵，领取新蛋并检查精华。"""
        def find(img, box, word):
            return self._find_ocr_text_centers(img, box, word) if img is not None else []

        def next_page(buttons, wait=2):
            if not buttons:
                return None
            self.click(*buttons[0])
            self.delay(wait)
            return shot()

        spring = find(shot(), (770, 390, 1100, 545), '公会温泉')
        if not spring:
            print('未找到公会温泉入口')
            return False
        x, y = spring[0]
        self.click(x, y-65)
        self.delay(5)
        img = shot()
        if find(img, (780, 70, 1640, 225), '新精灵'):
            img = next_page(find(img, (960, 830, 1380, 1010), '领取'))
            if img is None:
                return False
            print('已点击领取昨日孵化精灵')
        egg = find(img, (1390, 915, 1750, 1075), '领取蛋')
        if egg:
            img = next_page(egg)
            img = next_page(find(img, (730, 635, 1100, 825), '领取蛋'))
            img = next_page(find(img, (875, 525, 1180, 725), '确定'))
            img = next_page(find(img, (990, 780, 1370, 970), '确定'))
        if not find(img, (700, 925, 1600, 1060), '孵化中'):
            print('未确认温泉蛋正在孵化')
            return False
        essence = find(img, (1520, 255, 1810, 400), '当前精华')
        if not essence:
            return False
        if progress.get('guild_essence_count', 0) < 3:
            self.click(*essence[0])
            self.delay(2)
            if not self._collect_guild_essence(shot, progress, save):
                return False
            if not find(shot(), (1520, 255, 1810, 400), '当前精华'):
                return False
        self.click(2060, 75)
        self.delay(5)
        return bool(find(shot(), (1850, 930, 2050, 1070), '占领奖励'))

    def complete_daily_guild(self, progress=None, save=None):
        """完成公会日常后前往温泉，晚间补领时直接进入温泉。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def shot():
            if not self.get_screenshot('pic'):
                print('公会任务截图失败')
                return None
            return Image.open(path)

        def click_text(img, box, word, offset_y=0):
            positions = self._find_ocr_text_centers(img, box, word)
            if not positions:
                print(f'公会任务未识别到“{word}”')
                return False
            x, y = min(positions, key=lambda p: p[1])
            self.click(x, y + offset_y)
            print(f'已点击公会{word}')
            return True

        def optional_reward(img):
            positions = self._find_ocr_text_centers(img, (950, 820, 1450, 1000), '确定')
            if positions:
                self.click(*positions[0])
                print('已确认公会奖励')
                self.delay(2)
                return shot()
            return img

        if progress is None:
            progress = {}
        if save is None:
            save = lambda: None
        # 地图归位到最左端；进入后滑至公会地图最右端。
        self.swipe_custom(300, 600, 2100, 600, 100)
        self.delay(2)
        img = shot()
        if img is None or not click_text(img, (1700, 800, 2000, 950), '公会', -50):
            return False
        self.delay(5)
        for _ in range(4):
            self.swipe_custom(1900, 500, 500, 500, 300)
            self.delay(1)
        if not progress.get('guild_complete') and not progress.get('guild_core_complete'):
            if not self._guild_core_tasks(shot, click_text, optional_reward, progress, save):
                return False
            progress['guild_core_complete'] = True
            save()
            for _ in range(4):
                self.swipe_custom(1900, 500, 500, 500, 300)
                self.delay(1)
        if not self._guild_spring(shot, progress, save):
            return False
        self.click(2070, 70)
        self.delay(5)
        progress['guild_spring_checked'] = True
        if datetime.now().hour >= 22:
            progress['guild_spring_evening'] = True
        print('公会温泉检查完成，已退出公会')
        return True

    def _guild_core_tasks(self, shot, click_text, optional_reward, progress, save):
        img = shot()
        if img is None or not click_text(img, (1850, 930, 2050, 1070), '占领奖励'):
            return False
        self.delay(2)
        img = shot()
        if img is None:
            return False
        img = optional_reward(img)
        if img is None or not click_text(img, (1100, 930, 1350, 1070), '称号榜'):
            return False
        self.delay(2)
        img = shot()
        if img is None or not click_text(img, (1600, 630, 2000, 800), '每日礼包一览'):
            return False
        self.delay(2)
        img = shot()
        if img is None or not click_text(img, (1350, 450, 1600, 630), '领取'):
            return False
        self.delay(2)
        img = shot()
        if img is None:
            return False
        img = optional_reward(img)
        if img is None or not self._find_ocr_text_centers(img, (850, 20, 1550, 180), '训练师称号'):
            print('未确认返回训练师称号页面')
            return False
        self.click(2015, 125)
        self.delay(2)

        img = shot()
        if img is None or not click_text(img, (1550, 750, 1800, 930), '研究院', -50):
            return False
        self.delay(2)
        img = shot()
        if img is None or not click_text(img, (1000, 900, 1400, 1050), '一键捐献'):
            return False
        self.delay(2)
        img = shot()
        if img is None or not click_text(img, (700, 300, 1050, 450), '金币捐献', 100):
            return False
        self.delay(2)
        img = shot()
        if img is None:
            return False
        confirms = self._find_ocr_text_centers(img, (850, 500, 1150, 700), '确定')
        if confirms:
            self.click(*confirms[0])
            print('已确认金币捐献')
            self.delay(2)
            img = shot()
            if img is None:
                return False
        elif self._find_ocr_text_centers(img, (900, 800, 1400, 950), '捐献设置'):
            print('未出现捐献确认弹窗，已确认捐献界面，按捐献步骤完成处理')
        else:
            print('未识别到捐献确认弹窗或捐献界面')
            return False
        if not self._find_ocr_text_centers(img, (900, 800, 1400, 950), '捐献设置'):
            print('未确认返回捐献页面')
            return False
        self.click(1795, 125)
        self.delay(2)
        img = shot()
        if img is None or not self._find_ocr_text_centers(img, (1000, 900, 1400, 1050), '一键捐献'):
            print('未确认返回研究所')
            return False
        self.click(2015, 125)
        self.delay(2)

        img = shot()
        if img is None or not click_text(img, (600, 750, 950, 930), '训练所', -50):
            return False
        self.delay(2)
        img = shot()
        if img is None:
            return False
        already_accelerated = self._find_ocr_text_centers(img, (1650, 280, 1950, 700), '已加速')
        if not already_accelerated:
            if not click_text(img, (1650, 300, 1950, 450), '加速'):
                return False
            self.delay(2)
            img = shot()
            if img is None:
                return False
            already_accelerated = self._find_ocr_text_centers(img, (1650, 280, 1950, 700), '已加速')
        if already_accelerated:
            print('训练位已显示“已加速”，按加速步骤完成处理')
        else:
            for index, position in enumerate(((540, 470), (1325, 470), (540, 750), (1325, 750))):
                if index:
                    img = shot()
                if img is None or not self._find_ocr_text_centers(img, (700, 200, 1700, 310), '加速训练'):
                    print('未确认训练加速页面，停止点击精灵')
                    return False
                self.click(*position)
                print(f'已点击训练精灵{position}')
                self.delay(1)
            self.click(2015, 125)
            self.delay(2)
            img = shot()
            if img is None or not self._find_ocr_text_centers(img, (1650, 300, 1950, 450), '加速'):
                print('未确认返回训练位列表')
                return False
        self.click(2015, 125)
        self.delay(2)
        img = shot()
        if img is None or not self._find_ocr_text_centers(img, (1850, 930, 2050, 1070), '占领奖励'):
            print('未确认返回公会页面')
            return False
        return self._guild_left_tasks(shot, progress, save)

    def collect_friend_stamina(self):
        """在好友页面依次赠送、领取体力并返回主界面。"""
        path = os.path.join(os.path.dirname(__file__), 'pic', 'screenshot.png')

        def screenshot():
            if not self.get_screenshot('pic'):
                print('好友体力截图失败')
                return None
            return Image.open(path)

        def click_text(img, box, keyword):
            positions = self._find_ocr_text_centers(img, box, keyword)
            if not positions:
                print(f'好友体力页面未识别到“{keyword}”')
                return False
            self.click(*positions[0])
            print(f'已点击{keyword}: {positions[0]}')
            return True

        img = screenshot()
        if img is None or not click_text(img, (1550, 930, 1850, 1080), '好友'):
            return False
        self.delay(5)
        img = screenshot()
        if img is None:
            return False

        # 发布清单确认框会遮住下方的“确定发布”，按顺序识别前景按钮。
        popup_steps = [
            ('好的', (850, 500, 1150, 700)),
            ('确定发布', (1250, 650, 1550, 850)),
            ('确定', (850, 550, 1150, 750)),
            ('我知道了', (1000, 650, 1400, 850)),
        ]
        first = self._find_ocr_text_centers(img, popup_steps[0][1], popup_steps[0][0])
        if first:
            for index, (word, box) in enumerate(popup_steps):
                positions = first if index == 0 else []
                for attempt in range(3):
                    if positions:
                        break
                    img = screenshot()
                    if img is None:
                        return False
                    positions = self._find_ocr_text_centers(img, box, word)
                    if not positions and attempt < 2:
                        self.delay(1)
                if not positions:
                    print(f'好友清单弹窗未识别到“{word}”')
                    return False
                self.click(*positions[0])
                print(f'已点击好友清单弹窗“{word}”')
                self.delay(2)
            img = screenshot()
            if img is None:
                return False
        else:
            # 也可能已经发布过，由系统直接展示“我的需求”。
            positions = self._find_ocr_text_centers(img, popup_steps[3][1], '我知道了')
            if positions:
                self.click(*positions[0])
                print('已关闭好友需求提示')
                self.delay(2)
                img = screenshot()
                if img is None:
                    return False

        if not click_text(img, (600, 900, 850, 1080), '赠送体力'):
            return False
        self.delay(2)
        img = screenshot()
        if img is None or not click_text(img, (1780, 770, 2050, 900), '一键赠送'):
            return False
        self.delay(2)
        img = screenshot()
        if img is None:
            return False
        confirm_box = (850, 500, 1550, 1030)
        confirms = self._find_ocr_text_centers(img, confirm_box, '确定')
        if confirms:
            self.click(*confirms[0])
            self.delay(2)
            img = screenshot()
            if img is None:
                return False
        if not click_text(img, (1500, 770, 1780, 900), '一键领取'):
            return False
        self.delay(2)
        img = screenshot()
        if img is None:
            return False
        confirms = self._find_ocr_text_centers(img, confirm_box, '确定')
        if confirms:
            self.click(*confirms[0])
            self.delay(2)
            img = screenshot()
            if img is None:
                return False
        title = self._ocr_region(img, (950, 0, 1450, 120)) or ''
        if '赠送体力' not in title:
            print(f'无法确认好友体力页面已返回: {title}')
            return False
        self.click(2108, 53)
        self.delay(5)
        print('好友体力处理完成，已关闭好友页面')
        return True

    def _auto_online_task(self, name, action, require_success=True, retry_after_restart=True,
                          retry_guard=None, retry_action=None):
        """任务失败后重启，恢复成功则立即重试一次，连续失败留待下轮巡检。"""
        for attempt in range(2 if retry_after_restart else 1):
            try:
                result = (retry_action if attempt and retry_action else action)()
                if result or (not require_success and result is None):
                    return True
                print(f'{name}未完成，准备重启游戏恢复页面')
            except Exception as e:
                print(f'{name}执行异常: {e}，准备重启游戏恢复页面')
            self._auto_online_recovery_pending = True
            try:
                if self.restart_game():
                    self._auto_online_recovery_pending = False
                else:
                    print('游戏恢复未确认完成，等待下一轮巡检')
                    return False
            except Exception as e:
                print(f'游戏重启异常: {e}，等待下一轮巡检')
                return False
            if attempt == 0 and retry_after_restart:
                if retry_guard is not None and not retry_guard():
                    print(f'{name}已不在允许执行的时间段，跳过重试')
                    return False
                print(f'游戏恢复完成，立即重试{name}')
            elif attempt:
                print(f'{name}重试后仍未完成，等待下一轮巡检')
        return False

    def _today_online_records(self, records):
        """每日任务只保留当天，间隔任务独立保存最近一次完成时间。"""
        today = datetime.now().date().isoformat()
        progress = records.get(today, {})
        timers = records.get('interval_tasks', {})
        if not isinstance(progress, dict) or not isinstance(timers, dict):
            raise ValueError('挂机进度或间隔任务记录格式错误')
        progress = progress.copy()
        timers = timers.copy()
        # 兼容按日期存放的旧时间，首次读写时迁移每项最新的时间。
        for key in ('mining_completed_at', 'friend_town_completed_at'):
            progress.pop(key, None)
            values = [data[key] for day, data in records.items()
                      if day != 'interval_tasks' and isinstance(data, dict) and key in data]
            if values:
                if key in timers:
                    values.append(timers[key])
                timers[key] = max(values, key=self._interval_timestamp)
        result = {today: progress}
        if timers:
            result['interval_tasks'] = timers
        return result

    def _load_daily_online_records(self, path):
        """加载按日期保存的挂机进度；损坏时交给调用方处理，不覆盖旧记录。"""
        if not os.path.exists(path):
            return {}
        with open(path, 'r', encoding='utf-8') as file:
            records = json.load(file)
        if not isinstance(records, dict):
            raise ValueError('每日挂机记录格式错误')
        saved = records
        records = self._today_online_records(saved)
        for day, data in records.items():
            if day == 'interval_tasks':
                continue
            if (not isinstance(data, dict)
                    or type(data.get('friend_pve_count', 0)) is not int
                    or not 0 <= data.get('friend_pve_count', 0) <= 5
                    or type(data.get('tavern_complete', False)) is not bool
                    or type(data.get('kings_road_complete', False)) is not bool
                    or type(data.get('temple_complete', False)) is not bool
                    or type(data.get('temple_before', 0)) is not int
                    or type(data.get('guild_essence_count', 0)) is not int
                    or not 0 <= data.get('guild_essence_count', 0) <= 3
                    or type(data.get('guild_complete', False)) is not bool):
                raise ValueError(f'每日挂机记录无效: {day}')
            entries = data.get('friend_stamina_entries', {})
            if not isinstance(entries, dict):
                raise ValueError(f'好友体力记录格式错误: {day}')
            for slot, timestamp in entries.items():
                try:
                    recorded_at = datetime.fromisoformat(timestamp)
                except (TypeError, ValueError) as e:
                    raise ValueError(f'好友体力进入时间无效: {day}') from e
                if (slot not in ('6点', '23点') or recorded_at.tzinfo is not None
                        or recorded_at.strftime('%Y-%m-%d') != day
                        or self._friend_stamina_slot(recorded_at) != slot):
                    raise ValueError(f'好友体力时段记录无效: {day}')
        if records != saved:
            self._save_daily_online_records(path, records)
        return records

    def _save_daily_online_records(self, path, records):
        """先写临时文件再替换，避免中断时损坏已有记录。"""
        records = self._today_online_records(records)
        temp_path = path + '.tmp'
        with open(temp_path, 'w', encoding='utf-8') as file:
            json.dump(records, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, path)

    @staticmethod
    def _interval_timestamp(value):
        try:
            timestamp = datetime.fromisoformat(value)
        except (TypeError, ValueError) as e:
            raise ValueError('间隔任务完成时间格式错误') from e
        if timestamp.tzinfo is not None:
            raise ValueError('间隔任务完成时间应为本地时间')
        return timestamp

    def _interval_due(self, records, key, now, hours, *, strict=False):
        value = records.get('interval_tasks', {}).get(key)
        if value is None:
            return True
        elapsed = now - self._interval_timestamp(value)
        interval = timedelta(hours=hours)
        return elapsed > interval if strict else elapsed >= interval

    def _mining_due(self, records, now):
        return self._interval_due(records, 'mining_completed_at', now, 6, strict=True)

    def _friend_stamina_slot(self, now):
        """返回当天当前生效的好友体力时段；不补跑已过去的时段。"""
        if now.hour >= 23:
            return '23点'
        if now.hour >= 6:
            return '6点'
        return None

    def _friend_town_due(self, records, now):
        return self._interval_due(records, 'friend_town_completed_at', now, 6)

    def auto_online(self):
        """自动在线：定时重启、领取体力、监测好友PVE并在中午后自动PVP。"""
        from datetime import datetime
        print("自动在线模式已启动：每天23:00和4:00重启，12:00-14:00和18:00-20:00领取体力，12:00-16:00自动PVP...")
        last_periodic_check = 0  # 上次十分钟巡检时间戳
        completed_stamina_slot = None
        completed_pvp_date = None
        attempted_tavern_date = None
        attempted_kings_road_date = None
        daily_records_path = os.path.join(os.path.dirname(__file__), 'daily_online_records.json')
        pending_daily_records = None
        self._auto_online_recovery_pending = False
        while True:
            now = datetime.now()
            current_hour = now.hour
            current_minute = now.minute
            current_ts = time.time()
            # 到达23:00或4:00时执行重启
            if (current_hour == 23 or current_hour == 4) and current_minute == 0:
                print("当前时间 %s，开始重启游戏..." % now.strftime('%H:%M:%S'))
                restart_ready = self._auto_online_task('定时重启', self.restart_game, retry_after_restart=False)
                # 4点重启后检查签到奖励
                if current_hour == 4 and restart_ready:
                    self.delay(10)
                    if self._auto_online_task('签到和在线奖励', self.check_sign_reward):
                        self._auto_online_task('世界树奖励', self.claim_morning_world_tree_reward)
                    else:
                        print("签到或在线奖励流程未完成，跳过世界树每日奖励")
                elif current_hour == 4:
                    print("新技能弹窗尚未清理完成，跳过本次签到和后续福利流程")
                print("重启完成，等待下一轮...")
                self.delay(120)  # 重启后等待2分钟避免重复触发

            # 所有追加的挂机任务统一每10分钟巡检一次。
            if current_ts - last_periodic_check >= 600:
                # 前面的签到/在线奖励可能阻塞较久，使用实际开始巡检的时间。
                last_periodic_check = time.time()
                if self._auto_online_recovery_pending:
                    print('上次恢复未完成，重新尝试重启游戏')
                    try:
                        self._auto_online_recovery_pending = not self.restart_game()
                    except Exception as e:
                        print(f'游戏重启异常: {e}，等待下一轮巡检')
                    continue
                # 主循环断线检测也遵循十分钟巡检间隔。
                try:
                    disconnected = self.check_and_restart_network_disconnect()
                except Exception as e:
                    print(f'断线检查异常: {e}，重启游戏恢复')
                    self._auto_online_task('断线恢复', lambda: False, retry_after_restart=False)
                    continue
                if disconnected:
                    self.delay(30)
                    continue

                now = datetime.now()
                current_date_key = now.strftime('%Y-%m-%d')
                try:
                    if pending_daily_records is not None:
                        self._save_daily_online_records(daily_records_path, pending_daily_records)
                        pending_daily_records = None
                    daily_records = self._load_daily_online_records(daily_records_path)
                    daily_progress = daily_records.setdefault(current_date_key, {})
                except (OSError, ValueError) as e:
                    print(f'每日挂机记录读取失败，跳过本轮任务以避免重复执行: {e}')
                    continue
                if now.hour >= 6 and (not daily_progress.get('guild_complete')
                                      or self._guild_spring_due(daily_progress, now.hour)):
                    print('开始执行每日公会任务')
                    def run_guild():
                        return self.complete_daily_guild(
                            daily_progress, lambda: self._save_daily_online_records(daily_records_path, daily_records))
                    if not self._auto_online_task('公会任务', run_guild):
                        continue
                    daily_progress['guild_complete'] = True
                    daily_progress.pop('guild_core_complete', None)
                    try:
                        self._save_daily_online_records(daily_records_path, daily_records)
                    except OSError as e:
                        pending_daily_records = daily_records
                        print(f'保存公会任务进度失败: {e}')
                        continue
                if now.hour >= 6 and not daily_progress.get('temple_complete'):
                    print('开始执行每日挑战神殿')
                    def run_temple():
                        return self.complete_daily_temple(
                            daily_progress, lambda: self._save_daily_online_records(daily_records_path, daily_records))
                    if not self._auto_online_task('挑战神殿', run_temple):
                        continue
                    daily_progress['temple_complete'] = True
                    daily_progress.pop('temple_before', None)
                    try:
                        self._save_daily_online_records(daily_records_path, daily_records)
                    except OSError as e:
                        pending_daily_records = daily_records
                        print(f'保存挑战神殿进度失败: {e}')
                        continue
                if now.hour >= 10 and attempted_tavern_date != current_date_key:
                    if daily_progress.get('tavern_complete'):
                        print('今日天王酒馆已完成，跳过')
                    else:
                        print('开始执行每日天王酒馆任务')
                        if not self._auto_online_task('天王酒馆', self.complete_tianwang_tavern):
                            continue
                        daily_progress['tavern_complete'] = True
                        try:
                            self._save_daily_online_records(daily_records_path, daily_records)
                        except OSError as e:
                            pending_daily_records = daily_records
                            print(f'保存天王酒馆进度失败: {e}')
                            continue
                    attempted_tavern_date = current_date_key

                if now.hour >= 10 and attempted_kings_road_date != current_date_key:
                    if daily_progress.get('kings_road_complete'):
                        print('今日王者之路已完成，跳过')
                    else:
                        print('开始执行每日王者之路任务')
                        if not self._auto_online_task('王者之路', self.complete_kings_road):
                            continue
                        daily_progress['kings_road_complete'] = True
                        try:
                            self._save_daily_online_records(daily_records_path, daily_records)
                        except OSError as e:
                            pending_daily_records = daily_records
                            print(f'保存王者之路进度失败: {e}')
                            continue
                    attempted_kings_road_date = current_date_key

                now = datetime.now()
                current_date_key = now.strftime('%Y-%m-%d')
                daily_progress = daily_records.setdefault(current_date_key, {})
                friend_slot = self._friend_stamina_slot(now)
                friend_entries = daily_progress.get('friend_stamina_entries', {})
                if friend_slot and friend_slot not in friend_entries:
                    entered_at = datetime.now()
                    print(f'开始执行好友体力任务：{friend_slot}时段')
                    if not self._auto_online_task('好友体力', self.collect_friend_stamina):
                        continue
                    entry_day = entered_at.strftime('%Y-%m-%d')
                    progress = daily_records.setdefault(entry_day, {})
                    progress.setdefault('friend_stamina_entries', {})[friend_slot] = entered_at.isoformat(timespec='seconds')
                    try:
                        self._save_daily_online_records(daily_records_path, daily_records)
                    except OSError as e:
                        pending_daily_records = daily_records
                        print(f'保存好友体力进入时间失败: {e}')
                        continue
                    print(f'已记录好友体力{friend_slot}时段进入时间: {entered_at:%Y-%m-%d %H:%M:%S}')

                stamina_slot = self._get_stamina_claim_slot(now)
                if stamina_slot and stamina_slot != completed_stamina_slot:
                    if self._auto_online_task('定时体力', lambda: self.claim_scheduled_stamina(stamina_slot),
                                              retry_guard=lambda: self._get_stamina_claim_slot(datetime.now()) == stamina_slot):
                        completed_stamina_slot = stamina_slot
                    else:
                        continue
                if daily_progress.get('friend_pve_count', 0) < 5:
                    pve_result = [None]
                    def run_friend_pve():
                        pve_result[0] = self.check_friend_pve()
                        return pve_result[0]
                    if not self._auto_online_task('好友PVE', run_friend_pve, require_success=False):
                        continue
                    if pve_result[0] == 'completed':
                        # 以战斗结束时的日期归档，避免跨午夜记错日期。
                        completed_day = datetime.now().strftime('%Y-%m-%d')
                        progress = daily_records.setdefault(completed_day, {})
                        progress['friend_pve_count'] = min(5, progress.get('friend_pve_count', 0) + 1)
                        try:
                            self._save_daily_online_records(daily_records_path, daily_records)
                        except OSError as e:
                            pending_daily_records = daily_records
                            print(f'保存好友PVE次数失败: {e}')
                            continue
                        print(f"今日好友PVE已记录{progress['friend_pve_count']}/5次")
                else:
                    print('今日好友PVE已达到5次，跳过来电检测')

                now = datetime.now()
                try:
                    mining_due = self._mining_due(daily_records, now)
                except ValueError as e:
                    print(f'无法判定抢矿间隔，跳过本轮抢矿: {e}')
                    mining_due = False
                if mining_due:
                    print('距离上次完成抢矿超过6小时，开始执行')
                    if not self._auto_online_task('自动抢矿', self.auto_mine_robbery):
                        continue
                    completed_at = datetime.now()
                    daily_records.setdefault('interval_tasks', {})['mining_completed_at'] = completed_at.isoformat(timespec='seconds')
                    try:
                        self._save_daily_online_records(daily_records_path, daily_records)
                    except OSError as e:
                        pending_daily_records = daily_records
                        print(f'保存抢矿完成时间失败: {e}')
                        continue
                    print(f'已记录抢矿完成时间: {completed_at:%Y-%m-%d %H:%M:%S}')

                try:
                    town_due = self._friend_town_due(daily_records, datetime.now())
                except ValueError as e:
                    print(f'无法判定好友小镇巡检间隔: {e}')
                    town_due = False
                if town_due:
                    print('开始执行好友小镇巡检')
                    if not self._auto_online_task('好友小镇', self.inspect_friend_town):
                        continue
                    completed_at = datetime.now()
                    daily_records.setdefault('interval_tasks', {})['friend_town_completed_at'] = completed_at.isoformat(timespec='seconds')
                    try:
                        self._save_daily_online_records(daily_records_path, daily_records)
                    except OSError as e:
                        pending_daily_records = daily_records
                        print(f'保存好友小镇巡检时间失败: {e}')
                        continue
                    print(f'已记录好友小镇巡检时间: {completed_at:%Y-%m-%d %H:%M:%S}')

                # 自动PVP必须在当天12点档体力领取流程完成后启动。
                now = datetime.now()
                current_date_key = now.strftime('%Y-%m-%d')
                stamina_completed_today = (
                    completed_stamina_slot is not None
                    and completed_stamina_slot.startswith(current_date_key + ':')
                )
                if (12 <= now.hour < 16 and stamina_completed_today
                        and completed_pvp_date != current_date_key):
                    if self._auto_online_task('PVP准备', self.prepare_scheduled_pvp,
                                              retry_guard=lambda: 12 <= datetime.now().hour < 16):
                        # 进入现有PVP循环前先记为完成，避免循环返回后当天重复初始化。
                        completed_pvp_date = current_date_key
                        print("阵容准备完成，启动纯人机自动PVP模式")
                        def run_scheduled_pvp(rounds=10):
                            result = self.duizhan_battle(
                                self.device_id, False, True, scheduled_stop_hour=16,
                                restart_on_disconnect=True, battle_count=rounds
                            )
                            if result == 'pvp_unrecognized':
                                return False
                            if result != 'restarted_disconnect':
                                self.click(2070, 50)
                                print("已点击右上角X，退出PVP对战中心")
                                self.delay(1)
                            return True
                        def retry_scheduled_pvp():
                            remaining = self._pvp_remaining
                            return remaining == 0 or (self.prepare_scheduled_pvp() and run_scheduled_pvp(remaining))
                        if not self._auto_online_task('自动PVP', run_scheduled_pvp,
                                                      retry_guard=lambda: 12 <= datetime.now().hour < 16,
                                                      retry_action=retry_scheduled_pvp):
                            continue
                    else:
                        continue
            self.delay(30)  # 每30秒检查一次时间

    def _get_stamina_claim_slot(self, now):
        """返回当前应执行的每日体力领取时段标识。"""
        date_key = now.strftime('%Y-%m-%d')
        if 18 <= now.hour < 20:
            return f'{date_key}:18'
        if 12 <= now.hour < 14:
            return f'{date_key}:12'
        return None

    def claim_scheduled_stamina(self, stamina_slot):
        """打开任务页，领取当前时段可领取的体力。"""
        print(f"开始执行定时体力领取: {stamina_slot}")
        self.click(2080, 650)
        print("已点击主界面右侧任务按钮")
        self.delay(2)
        if not self.get_screenshot('pic'):
            return False

        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        img = Image.open(path)
        title = self._ocr_region(img, (250, 0, 650, 120))
        if "任务" not in title:
            print("未识别到任务页，下一次十分钟巡检时重试体力领取")
            return False

        # 领取后列表可能重新排列，每次确认奖励后重新截图定位下一项。
        for _ in range(30):
            claim_buttons = self._find_ocr_text_centers(
                img, (1450, 280, 1800, 750), "领取"
            )
            if not claim_buttons:
                print("当前任务页没有可领取的任务奖励")
                break
            button_position = min(claim_buttons, key=lambda position: position[1])
            self.click(*button_position)
            print(f"已点击任务领取按钮{button_position}")
            self.delay(2)
            if not self._confirm_stamina_reward():
                return False
            if not self.get_screenshot('pic'):
                return False
            img = Image.open(path)
            title = self._ocr_region(img, (250, 0, 650, 120))
            if '任务' not in title:
                print('确认奖励后未返回任务页面')
                return False
        else:
            print('连续领取30项任务后仍未结束，停止并检查页面')
            return False

        self.click(2070, 50)
        print("已关闭任务窗口")
        self.delay(1)
        return True

    def _confirm_stamina_reward(self):
        """领取体力成功后确认奖励弹窗，再由调用方关闭任务窗口。"""
        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        confirm_buttons = []
        for attempt in range(3):
            if not self.get_screenshot('pic'):
                return False
            img = Image.open(path)
            confirm_buttons = self._find_ocr_text_centers(
                img, (850, 750, 1550, 1030), "确定"
            )
            if confirm_buttons:
                break
            if attempt < 2:
                self.delay(1)
        if not confirm_buttons:
            print("领取后连续未识别到奖励确认弹窗")
            return False

        self.click(*confirm_buttons[0])
        print(f"已点击奖励弹窗确定按钮{confirm_buttons[0]}")
        self.delay(0.5)
        return True

    def _find_pvp_center(self, img):
        """在当前地图截图中返回“对战中心”文字的实际中心坐标。"""
        centers = self._find_ocr_text_centers(
            img, (200, 180, 2200, 850), "对战中心"
        )
        return centers[0] if centers else None

    def enter_pvp_center(self, max_swipes=10):
        """在世界地图中滑动搜索并进入PVP对战中心。"""
        path = os.path.dirname(__file__) + '/pic/screenshot.png'

        # 如果已经在玩家对战中心，不再滑动或重复点击。
        self.get_screenshot('pic')
        current_img = Image.open(path)
        current_page_text = self._ocr_region(current_img, (700, 0, 1700, 150))
        if "在线匹配" in current_page_text or "玩家对战中心" in current_page_text:
            print("当前已在PVP对战中心")
            return True

        # 长距离快速右划，先将地图归位到最左侧。
        self.swipe_custom(300, 600, 2100, 600, 100)
        print("已快速右划地图，尝试归位到最左侧")
        self.delay(1)

        for scan_index in range(max_swipes + 1):
            self.get_screenshot('pic')
            img = Image.open(path)
            pvp_position = self._find_pvp_center(img)
            if pvp_position:
                self.click(*pvp_position)
                print(f"识别到PVP对战中心{pvp_position}，已点击进入")
                self.delay(5)
                return True

            if scan_index == max_swipes:
                break

            # 按实测有效坐标每次滑动200像素，移动后重新截图做非固定位置OCR。
            self.swipe_custom(1100, 460, 900, 460, 800)
            print(f"未发现对战中心，第{scan_index + 1}次从(1100,460)滑动到(900,460)")
            self.delay(1)

        print(f"连续扫描{max_swipes + 1}个地图位置，未识别到PVP对战中心")
        return False

    def prepare_scheduled_pvp(self):
        """进入PVP页、选择右侧编队并确认，为纯人机自动PVP做好准备。"""
        if not self.enter_pvp_center():
            return False

        path = os.path.dirname(__file__) + '/pic/screenshot.png'

        # 进入模式选择页后，先处理每天首次出现的匹配赛时间规则弹窗。
        self.get_screenshot('pic')
        mode_img = Image.open(path)
        if self._dismiss_pvp_daily_notice(mode_img):
            self.delay(2)

        # 规则弹窗只会出现在模式选择页；关闭后直接点击左侧经典模式板块。
        classic_mode_position = (945, 520)
        self.click(*classic_mode_position)
        print(f"已点击经典模式板块{classic_mode_position}")
        self.delay(5)

        self.get_screenshot('pic')
        pvp_img = Image.open(path)

        pvp_title = self._ocr_region(pvp_img, (700, 0, 1700, 150))
        if "玩家对战中心" not in pvp_title:
            print("未识别到玩家对战中心页面，下一次十分钟巡检时重试")
            return False

        lineup_buttons = self._find_ocr_text_centers(
            pvp_img, (500, 500, 1000, 850), "调整阵容"
        )
        if not lineup_buttons:
            print("玩家对战中心页面未识别到“调整阵容”按钮")
            return False
        self.click(*lineup_buttons[0])
        print(f"已点击调整阵容{lineup_buttons[0]}")
        self.delay(2)

        self.get_screenshot('pic')
        lineup_img = Image.open(path)
        lineup_title = self._ocr_region(lineup_img, (700, 0, 1700, 160))
        if "出战精灵" not in lineup_title:
            print("未识别到出战精灵编队页面")
            return False

        # 先确认编队窗口和“确定”按钮已完整显示，再操作编队位置。
        confirm_buttons = self._find_ocr_text_centers(
            lineup_img, (1750, 150, 2200, 350), "确定"
        )
        if not confirm_buttons:
            print("等待2秒后仍未识别到“确定”按钮，不点击编队")
            return False

        # 编队名称可能被用户修改，直接点击右侧确定按钮下方的编队按钮。
        team_position = (1939, 440)
        self.click(*team_position)
        print(f"已点击右侧编队按钮{team_position}")
        self.delay(1)

        # 编队按钮不会改变确认按钮位置，点击此前已确认出现的按钮。
        self.click(*confirm_buttons[0])
        print(f"已确认出战编队{confirm_buttons[0]}")
        self.delay(2)
        return True

    def _dismiss_pvp_daily_notice(self, img):
        """关闭每天首次进入玩家对战中心时出现的规则确认弹窗。"""
        button_region = (900, 500, 1500, 800)
        for keyword in ("确认", "确定"):
            confirm_buttons = self._find_ocr_text_centers(
                img, button_region, keyword
            )
            if confirm_buttons:
                self.click(*confirm_buttons[0])
                print(f"识别到对战中心首次进入确认弹窗，已点击{confirm_buttons[0]}")
                return True
        return False

    def _find_next_sign_reward(self, img):
        """根据绿色对勾找到按行排列的第一个未领取签到奖励。"""
        img_rgb = np.array(img.convert('RGB'))
        hsv = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2HSV)
        green_mask = cv2.inRange(
            hsv, np.array([35, 120, 100]), np.array([85, 255, 255])
        )

        # 只分析奖励格区域，排除页面其他绿色装饰。
        reward_mask = np.zeros_like(green_mask)
        reward_mask[250:1030, 600:1550] = green_mask[250:1030, 600:1550]
        component_count, _, stats, centers = cv2.connectedComponentsWithStats(
            reward_mask
        )

        claimed_centers = []
        for index in range(1, component_count):
            x, y, width, height, area = stats[index]
            center_x = int(centers[index][0])
            center_y = int(centers[index][1])
            fill_ratio = area / float(width * height)
            # 已领取对勾在当前分辨率约为60x47；排除绿色道具本身。
            if (45 <= width <= 75 and 35 <= height <= 65
                    and 500 <= area <= 1300
                    and 0.15 <= fill_ratio <= 0.35
                    and center_y <= 900):
                claimed_centers.append((center_x, center_y))

        column_centers = (756, 933, 1111, 1288, 1465)
        if not claimed_centers:
            # 月初尚无任何已领取格时，领取左上角第一个奖励。
            return 756, 440

        last_claimed = max(claimed_centers, key=lambda position: (position[1], position[0]))
        column_index = min(
            range(len(column_centers)),
            key=lambda index: abs(column_centers[index] - last_claimed[0])
        )
        if column_index < len(column_centers) - 1:
            return column_centers[column_index + 1], last_claimed[1]
        return column_centers[0], last_claimed[1] + 177

    def check_sign_reward(self):
        """领取每日签到奖励，随后在福利窗口中执行在线奖励抽奖。"""
        print("检查签到奖励...")
        self.get_screenshot('pic')
        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        img = Image.open(path)
        sign_text = self._ocr_region(img, (650, 90, 1450, 330))
        if "签到奖励" not in sign_text:
            print("无签到奖励窗口")
            return False

        if "今日已签到" in sign_text:
            print("今日签到奖励已经领取，继续处理在线奖励")
        elif "今日未签到" not in sign_text:
            print(f"签到状态识别不明确，不执行领取: {sign_text}")
            return False
        else:
            reward_position = self._find_next_sign_reward(img)
            self.click(*reward_position)
            print(f"已点击第一个未领取的签到奖励{reward_position}")
            self.delay(2)

            # 弹窗存在动画延迟，最多截图确认3次；没有“确定”绝不盲点。
            confirm_buttons = []
            for popup_check_index in range(3):
                self.get_screenshot('pic')
                reward_img = Image.open(path)
                confirm_buttons = self._find_ocr_text_centers(
                    reward_img, (850, 750, 1550, 1030), "确定"
                )
                if confirm_buttons:
                    break
                if popup_check_index < 2:
                    self.delay(1)

            if not confirm_buttons:
                print("点击签到奖励后连续未识别到“确定”按钮，关闭福利窗口")
                self.click(2070, 50)
                self.delay(1)
                return False

            self.click(*confirm_buttons[0])
            print(f"已点击签到奖励确定按钮{confirm_buttons[0]}")
            self.delay(2)

        return self.collect_online_rewards()

    def _is_online_energy_complete(self, text):
        """容错识别在线奖励的能量收集完成文案。"""
        normalized_text = re.sub(r'[\s，。！？、,.!~～]+', '', text or '')
        completion_phrases = (
            "能量已经收集完",
            "能量已收集完",
            "能量已经收集完成",
            "能量收集完成",
        )
        if any(phrase in normalized_text for phrase in completion_phrases):
            return True

        # 允许OCR在“能量”和“收集完”之间混入少量误识别字符。
        return (
            "能量" in normalized_text
            and ("收集完" in normalized_text or "收集完成" in normalized_text)
        )

    def _get_online_energy_status(self, img):
        """识别转盘下方状态：complete、available、waiting或unknown。"""
        status_text = self._ocr_region(img, (650, 850, 1350, 1030))
        normalized_text = re.sub(r'\s+', '', status_text or '')
        if self._is_online_energy_complete(normalized_text):
            return 'complete', status_text
        if ("当前可以采集能量" in normalized_text
                or ("可以" in normalized_text and "采集能量" in normalized_text)):
            return 'available', status_text
        if "剩余时间" in normalized_text or "下次获取" in normalized_text:
            return 'waiting', status_text
        return 'unknown', status_text

    def collect_online_rewards(self):
        """切换到在线奖励，等待一小时后完成四次转盘抽奖。"""
        path = os.path.dirname(__file__) + '/pic/screenshot.png'
        self.get_screenshot('pic')
        benefits_img = Image.open(path)
        online_tabs = self._find_ocr_text_centers(
            benefits_img, (250, 400, 650, 800), "在线奖励"
        )
        if not online_tabs:
            print("福利窗口中未识别到“在线奖励”标签")
            self.click(2070, 50)
            self.delay(1)
            return False

        self.click(*online_tabs[0])
        print(f"已切换到在线奖励{online_tabs[0]}")
        self.delay(2)
        self.get_screenshot('pic')
        online_img = Image.open(path)
        online_text = self._ocr_region(online_img, (650, 100, 2100, 900))
        if "能量站" not in online_text and "能量转盘" not in online_text:
            print("未识别到在线奖励转盘页面，关闭福利窗口")
            self.click(2070, 50)
            self.delay(1)
            return False

        print("在线奖励页面已打开，等待1小时后开始收集可用能量...")
        if not self._delay_with_disconnect_monitor(3600):
            print("等待在线奖励期间发生断线，游戏已重启，本次福利流程结束")
            return False

        wheel_center = (985, 560)
        completed_draws = 0
        # 正常每天可积累4次，但页面可能还保留登录时已有的一次；以页面状态为准。
        max_draw_attempts = 8
        for draw_index in range(max_draw_attempts):
            self.click(*wheel_center)
            print(f"已点击转盘中心，开始第{draw_index + 1}次抽奖")
            self.delay(5)

            # 弹窗可能有动画，最多截图确认3次；没有“确定”绝不盲点。
            confirm_buttons = []
            for popup_check_index in range(3):
                self.get_screenshot('pic')
                reward_img = Image.open(path)
                confirm_buttons = self._find_ocr_text_centers(
                    reward_img, (850, 750, 1550, 1030), "确定"
                )
                if confirm_buttons:
                    break
                if popup_check_index < 2:
                    self.delay(2)

            if not confirm_buttons:
                print(f"第{draw_index + 1}次抽奖连续未识别到奖品确定按钮，停止流程")
                self.click(2070, 50)
                self.delay(1)
                return False

            self.click(*confirm_buttons[0])
            completed_draws += 1
            print(f"第{draw_index + 1}次抽奖完成，已点击确定{confirm_buttons[0]}")

            # 等到奖品弹窗确实关闭并能识别转盘状态，再决定下一步。
            wheel_status = 'unknown'
            wheel_status_text = ''
            for state_check_index in range(5):
                self.delay(2)
                self.get_screenshot('pic')
                state_img = Image.open(path)
                wheel_status, wheel_status_text = self._get_online_energy_status(
                    state_img
                )
                if wheel_status in ('complete', 'available'):
                    break
                if wheel_status == 'waiting':
                    print("下一次能量尚未就绪，继续等待")

            if wheel_status == 'complete':
                self.click(2070, 50)
                print(f"能量收集完成，共确认{completed_draws}次奖品，已关闭福利窗口")
                self.delay(1)
                return True

            if wheel_status == 'available':
                print("转盘仍显示当前可以采集能量，等待3秒后继续抽奖")
                self.delay(3)
                continue

            print(f"奖品弹窗关闭后无法确认转盘状态，不再进入外层任务: {wheel_status_text}")
            self.click(2070, 50)
            self.delay(1)
            return False

        print(f"连续确认{completed_draws}次奖品后转盘仍可抽奖，触发安全上限并关闭福利窗口")
        self.click(2070, 50)
        self.delay(1)
        return False

    def claim_morning_world_tree_reward(self):
        """早晨福利完成后，进入世界树领取每日三次通关奖励并返回主界面。"""
        path = os.path.dirname(__file__) + '/pic/screenshot.png'

        # 主界面左侧“冒险”入口为固定位置。
        self.click(384, 438)
        print("已点击主界面左侧冒险按钮")
        self.delay(5)

        self.get_screenshot('pic')
        region_img = Image.open(path)
        sinnoh_buttons = self._find_ocr_text_centers(
            region_img, (350, 900, 850, 1080), "神奥"
        )
        if not sinnoh_buttons:
            print("冒险区域页面未识别到“神奥”图标")
            return False
        self.click(*sinnoh_buttons[0])
        print(f"已点击神奥图标{sinnoh_buttons[0]}")
        self.delay(5)

        self.get_screenshot('pic')
        sinnoh_img = Image.open(path)
        world_tree_buttons = self._find_ocr_text_centers(
            sinnoh_img, (850, 450, 1450, 800), "世界树"
        )
        if not world_tree_buttons:
            print("神奥页面未识别到“世界树”")
            return False
        self.click(*world_tree_buttons[0])
        print(f"已点击世界树{world_tree_buttons[0]}")
        self.delay(5)

        self.get_screenshot('pic')
        world_tree_img = Image.open(path)
        clear_three_buttons = self._find_ocr_text_centers(
            world_tree_img, (1750, 550, 2150, 800), "通关3次"
        )
        if not clear_three_buttons:
            print("世界树页面未识别到“通关3次”按钮")
            return False
        self.click(*clear_three_buttons[0])
        print(f"已点击通关3次{clear_three_buttons[0]}")
        self.delay(3)

        self.get_screenshot('pic')
        reward_img = Image.open(path)
        confirm_buttons = self._find_ocr_text_centers(
            reward_img, (1050, 800, 1450, 1030), "确定"
        )
        if not confirm_buttons:
            print("世界树领奖弹窗未识别到“确定”按钮")
            return False
        self.click(*confirm_buttons[0])
        print(f"已确认领取世界树奖励{confirm_buttons[0]}")
        self.delay(2)

        # 关闭世界树外层页面，返回神奥地图。
        self.click(2100, 60)
        print("已关闭世界树页面")
        self.delay(5)

        self.get_screenshot('pic')
        map_img = Image.open(path)
        home_buttons = self._find_ocr_text_centers(
            map_img, (1950, 350, 2250, 650), "回家"
        )
        if not home_buttons:
            print("神奥地图未识别到“回家”按钮")
            return False
        self.click(*home_buttons[0])
        print(f"已点击回家{home_buttons[0]}，返回主界面")
        self.delay(5)
        return True

    def check_friend_pve(self):
        """监测好友PVE来电提醒"""
        print("检测好友PVE来电...")
        if not self.get_screenshot():
            print("设备重连失败，跳过本轮好友PVE来电检测")
            return False
        self.cut_pic((580, 420), (760, 470), '', 'pve_laidian')
        result = self.analyse_pic_word('pve_laidian', 0)
        if "来电提醒" in result:
            print("识别到来电提醒，点击接听")
            self.click(667, 445)
            self.delay(4)
            if not self.get_screenshot():
                print("设备重连失败，终止本轮好友PVE处理")
                return False
            self.click(800, 1010)
            self.delay(2)
            if not self.get_screenshot():
                print("设备重连失败，终止本轮好友PVE处理")
                return False
            self.cut_pic((650, 370), (810, 420), '', 'pve_tiaozhan')
            result2 = self.analyse_pic_word('pve_tiaozhan', 0)
            if "发起挑战" in result2:
                print("识别到发起挑战，点击挑战")
                self.click(734, 397)
                self.delay(10)
                if not self.get_screenshot():
                    print("设备重连失败，终止本轮好友PVE处理")
                    return False
                self.cut_pic((1950, 110), (2080, 160), '', 'pve_auto')
                result3 = self.analyse_pic_word('pve_auto', 0)
                if "自动" in result3:
                    print("未开启自动，点击自动")
                    self.click(2012, 98)
                else:
                    print("已开启自动")
                self.delay(20)
                self.click(2097, 523)
                print("PVE战斗结束，退出")
                return 'completed'
            else:
                print("未识别到发起挑战，跳过")
        else:
            print("无来电提醒")

if __name__ == '__main__':
    test = fuke('')
    test.start_play()
