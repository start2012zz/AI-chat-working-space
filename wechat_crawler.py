#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微信搜一搜爬虫
用于搜索微信公众号文章并保存前60个链接
"""

import requests
import json
import time
import random
import re
from urllib.parse import quote, urljoin
from typing import List, Dict, Optional
import csv
from datetime import datetime

class WeChatCrawler:
    def __init__(self):
        self.headers_list = [
            {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1',
            },
            {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive',
            },
            {
                'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive',
            }
        ]
        self.articles = []
        self.session = requests.Session()
        
        # 设置随机请求头
        self.rotate_headers()
        
        # 添加重试机制
        self.session.mount('http://', requests.adapters.HTTPAdapter(max_retries=3))
        self.session.mount('https://', requests.adapters.HTTPAdapter(max_retries=3))
    
    def rotate_headers(self):
        """随机轮换请求头"""
        headers = random.choice(self.headers_list)
        self.session.headers.update(headers)
        return headers
    
    def _make_request_with_retry(self, url: str, params: Dict = None, max_retries: int = 3) -> Optional[requests.Response]:
        """
        带重试的请求
        """
        for attempt in range(max_retries):
            try:
                # 轮换请求头
                self.rotate_headers()
                
                response = self.session.get(url, params=params, timeout=15)
                
                # 检查是否被反爬虫
                if response.status_code == 403 or '验证码' in response.text or '验证' in response.text:
                    print(f"检测到反爬虫措施，等待更长时间...")
                    time.sleep(random.uniform(10, 20))
                    continue
                
                response.raise_for_status()
                return response
                
            except requests.RequestException as e:
                print(f"请求失败 (尝试 {attempt + 1}/{max_retries}): {str(e)}")
                if attempt < max_retries - 1:
                    delay = random.uniform(5, 10)
                    print(f"等待{delay:.1f}秒后重试...")
                    time.sleep(delay)
                continue
                
        return None
    
    def search_articles(self, keyword: str, max_articles: int = 60) -> List[Dict]:
        """
        搜索微信公众号文章
        
        Args:
            keyword: 搜索关键词
            max_articles: 最大文章数量
            
        Returns:
            文章列表，包含标题、链接、摘要等信息
        """
        print(f"开始搜索关键词: {keyword}")
        self.articles = []
        
        # 尝试多个搜索源
        search_sources = [
            {
                'name': '搜狗微信搜索',
                'url': 'https://weixin.sogou.com/weixin',
                'params': {
                    'query': keyword,
                    'type': '2',  # 2表示搜索文章
                    'ie': 'utf8',
                    'page': 1
                }
            },
            {
                'name': '百度搜素',
                'url': 'https://www.baidu.com/s',
                'params': {
                    'wd': f'site:mp.weixin.qq.com {keyword}',
                    'pn': 0  # 从第1页开始
                }
            }
        ]
        
        for source in search_sources:
            try:
                print(f"尝试使用 {source['name']} 进行搜索...")
                articles_found = self._search_with_source(source, keyword, max_articles)
                
                if articles_found:
                    self.articles.extend(articles_found)
                    print(f"从 {source['name']} 找到 {len(articles_found)} 篇文章")
                    
                    if len(self.articles) >= max_articles:
                        self.articles = self.articles[:max_articles]
                        break
                        
            except Exception as e:
                print(f"使用 {source['name']} 搜索失败: {str(e)}")
                continue
        
        print(f"搜索完成，共找到{len(self.articles)}篇文章")
        return self.articles
    
    def _search_with_source(self, source: Dict, keyword: str, max_articles: int) -> List[Dict]:
        """
        使用特定搜索源进行搜索
        """
        articles = []
        page = 1
        
        while len(articles) < max_articles:
            try:
                print(f"正在获取第{page}页结果...")
                
                # 更新页码参数
                if source['name'] == '搜狗微信搜索':
                    source['params']['page'] = page
                else:  # 百度
                    source['params']['pn'] = (page - 1) * 10
                
                # 使用带重试的请求
                response = self._make_request_with_retry(source['url'], source['params'])
                
                if not response:
                    print(f"第{page}页请求失败，跳过...")
                    break
                
                # 根据搜索源解析结果
                if source['name'] == '搜狗微信搜索':
                    articles_on_page = self._parse_search_results(response.text, keyword)
                else:  # 百度
                    articles_on_page = self._parse_baidu_results(response.text, keyword)
                
                if not articles_on_page:
                    print(f"第{page}页没有找到更多文章，搜索结束")
                    break
                
                articles.extend(articles_on_page)
                print(f"第{page}页找到{len(articles_on_page)}篇文章，总共{len(articles)}篇")
                
                # 检查是否达到目标数量
                if len(articles) >= max_articles:
                    articles = articles[:max_articles]
                    break
                
                # 随机延迟，避免被反爬虫
                delay = random.uniform(3, 6)
                print(f"等待{delay:.1f}秒后继续...")
                time.sleep(delay)
                
                page += 1
                
            except requests.RequestException as e:
                print(f"请求失败: {str(e)}")
                break
            except Exception as e:
                print(f"解析失败: {str(e)}")
                break
        
        return articles
    
    def _parse_baidu_results(self, html_content: str, keyword: str) -> List[Dict]:
        """
        解析百度搜索结果
        """
        articles = []
        
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 查找百度搜索结果
            result_blocks = soup.find_all('div', class_='result')
            
            for block in result_blocks:
                try:
                    # 提取标题和链接
                    title_elem = block.find('h3')
                    if not title_elem:
                        continue
                    
                    link_elem = title_elem.find('a')
                    if not link_elem:
                        continue
                    
                    title = link_elem.get_text(strip=True)
                    url = link_elem.get('href', '')
                    
                    # 提取摘要
                    summary_elem = block.find('span', class_='content-right_8Zs40')
                    if not summary_elem:
                        summary_elem = block.find('div', class_=re.compile(r'c-span.*'))
                    summary = summary_elem.get_text(strip=True) if summary_elem else ''
                    
                    # 提取来源和日期信息
                    source_elem = block.find('span', class_='c-color-gray')
                    if source_elem:
                        source_info = source_elem.get_text(strip=True)
                        # 尝试提取日期
                        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', source_info)
                        date = date_match.group(1) if date_match else datetime.now().strftime('%Y-%m-%d')
                        author = source_info.split('-')[0].strip() if '-' in source_info else '微信公众号'
                    else:
                        author = '微信公众号'
                        date = datetime.now().strftime('%Y-%m-%d')
                    
                    # 只保留微信公众号的文章
                    if 'weixin.qq.com' in url or 'mp.weixin.qq.com' in url:
                        article = {
                            'title': title,
                            'url': url,
                            'summary': summary,
                            'author': author,
                            'date': date,
                            'keyword': keyword,
                            'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                        }
                        
                        articles.append(article)
                        
                except Exception as e:
                    print(f"解析百度单个结果时出错: {str(e)}")
                    continue
                    
        except Exception as e:
            print(f"解析百度搜索结果时出错: {str(e)}")
            
        return articles
    
    def _parse_search_results(self, html_content: str, keyword: str) -> List[Dict]:
        """
        解析搜索结果页面
        
        Args:
            html_content: 搜索结果页面的HTML内容
            keyword: 搜索关键词
            
        Returns:
            解析出的文章列表
        """
        articles = []
        
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 查找文章列表
            article_boxes = soup.find_all('div', class_='txt-box')
            
            for box in article_boxes:
                try:
                    # 提取标题和链接
                    title_elem = box.find('h3').find('a') if box.find('h3') else None
                    if not title_elem:
                        continue
                        
                    title = title_elem.get_text(strip=True)
                    url = title_elem.get('href', '')
                    
                    # 提取摘要
                    summary_elem = box.find('p', class_='txt-info')
                    summary = summary_elem.get_text(strip=True) if summary_elem else ''
                    
                    # 提取作者信息
                    author_elem = box.find('a', {'uigs': 'article_name_0'})
                    if not author_elem:
                        author_elem = box.find('div', class_='s-p').find('a') if box.find('div', class_='s-p') else None
                    author = author_elem.get_text(strip=True) if author_elem else '未知作者'
                    
                    # 提取日期
                    date_elem = box.find('span', string=re.compile(r'\d{4}-\d{2}-\d{2}'))
                    date = date_elem.string if date_elem else datetime.now().strftime('%Y-%m-%d')
                    
                    # 构建完整的URL
                    if url and not url.startswith('http'):
                        full_url = urljoin('https://weixin.sogou.com', url)
                    else:
                        full_url = url
                    
                    article = {
                        'title': title,
                        'url': full_url,
                        'summary': summary,
                        'author': author,
                        'date': date,
                        'keyword': keyword,
                        'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                    
                    articles.append(article)
                    
                except Exception as e:
                    print(f"解析单个文章时出错: {str(e)}")
                    continue
            
            # 如果BeautifulSoup解析失败，尝试使用正则表达式作为备选方案
            if not articles:
                print("BeautifulSoup解析失败，尝试使用正则表达式...")
                articles = self._parse_with_regex(html_content, keyword)
                
        except Exception as e:
            print(f"BeautifulSoup解析HTML时出错: {str(e)}")
            # 如果BeautifulSoup失败，使用正则表达式
            articles = self._parse_with_regex(html_content, keyword)
            
        return articles
    
    def _parse_with_regex(self, html_content: str, keyword: str) -> List[Dict]:
        """
        使用正则表达式解析搜索结果（备选方案）
        """
        articles = []
        
        try:
            # 更简单的正则表达式模式
            patterns = [
                # 模式1：匹配文章标题和链接
                r'<h3>.*?<a[^>]*href="([^"]*)"[^>]*>([^<]*)</a>.*?',
                # 模式2：匹配摘要
                r'<p[^>]*class="[^"]*txt-info[^"]*"[^>]*>([^<]*)</p>',
                # 模式3：匹配作者
                r'<a[^>]*>([^<]*?)</a>.*?<span>(\d{4}-\d{2}-\d{2})</span>'
            ]
            
            # 查找所有匹配的文章块
            article_blocks = re.findall(r'<div class="txt-box">(.*?)</div>', html_content, re.DOTALL)
            
            for block in article_blocks:
                try:
                    # 提取标题和URL
                    title_match = re.search(r'<h3>.*?<a[^>]*href="([^"]*)"[^>]*>(.*?)</a>', block, re.DOTALL)
                    if not title_match:
                        continue
                        
                    url = title_match.group(1)
                    title = re.sub(r'<[^>]*>', '', title_match.group(2)).strip()
                    
                    # 提取摘要
                    summary_match = re.search(r'<p[^>]*class="[^"]*txt-info[^"]*"[^>]*>([^<]*)</p>', block)
                    summary = summary_match.group(1).strip() if summary_match else ''
                    
                    # 提取作者和日期
                    author_date_match = re.search(r'<a[^>]*>([^<]*?)</a>.*?<span>(\d{4}-\d{2}-\d{2})</span>', block, re.DOTALL)
                    if author_date_match:
                        author = author_date_match.group(1).strip()
                        date = author_date_match.group(2)
                    else:
                        author = '未知作者'
                        date = datetime.now().strftime('%Y-%m-%d')
                    
                    # 构建完整的URL
                    if url and not url.startswith('http'):
                        full_url = urljoin('https://weixin.sogou.com', url)
                    else:
                        full_url = url
                    
                    article = {
                        'title': title,
                        'url': full_url,
                        'summary': summary,
                        'author': author,
                        'date': date,
                        'keyword': keyword,
                        'crawl_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    }
                    
                    articles.append(article)
                    
                except Exception as e:
                    print(f"正则表达式解析单个文章时出错: {str(e)}")
                    continue
                    
        except Exception as e:
            print(f"正则表达式解析HTML时出错: {str(e)}")
            
        return articles
    
    def save_to_json(self, filename: str = None) -> str:
        """
        将文章列表保存为JSON文件
        
        Args:
            filename: 输出文件名，如果为None则使用默认文件名
            
        Returns:
            保存的文件路径
        """
        if not filename:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"wechat_articles_{timestamp}.json"
        
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.articles, f, ensure_ascii=False, indent=2)
            
            print(f"文章列表已保存到: {filename}")
            return filename
            
        except Exception as e:
            print(f"保存JSON文件失败: {str(e)}")
            return ""
    
    def save_to_csv(self, filename: str = None) -> str:
        """
        将文章列表保存为CSV文件
        
        Args:
            filename: 输出文件名，如果为None则使用默认文件名
            
        Returns:
            保存的文件路径
        """
        if not filename:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"wechat_articles_{timestamp}.csv"
        
        if not self.articles:
            print("没有文章可保存")
            return ""
        
        try:
            with open(filename, 'w', encoding='utf-8-sig', newline='') as f:
                fieldnames = ['title', 'url', 'summary', 'author', 'date', 'keyword', 'crawl_time']
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                
                writer.writeheader()
                for article in self.articles:
                    writer.writerow(article)
            
            print(f"文章列表已保存到: {filename}")
            return filename
            
        except Exception as e:
            print(f"保存CSV文件失败: {str(e)}")
            return ""
    
    def print_summary(self):
        """打印搜索摘要"""
        if not self.articles:
            print("没有找到任何文章")
            return
        
        print("\n" + "="*80)
        print("搜索结果摘要")
        print("="*80)
        print(f"总文章数: {len(self.articles)}")
        print(f"搜索时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("\n前10篇文章:")
        print("-"*80)
        
        for i, article in enumerate(self.articles[:10], 1):
            print(f"{i}. {article['title']}")
            print(f"   作者: {article['author']}")
            print(f"   日期: {article['date']}")
            print(f"   链接: {article['url']}")
            print(f"   摘要: {article['summary'][:100]}...")
            print()

def main():
    """主函数"""
    print("微信搜一搜爬虫")
    print("="*50)
    
    # 获取用户输入
    keyword = input("请输入搜索关键词: ").strip()
    if not keyword:
        print("关键词不能为空")
        return
    
    try:
        max_num = int(input("请输入要获取的文章数量 (默认60): ") or "60")
    except ValueError:
        max_num = 60
    
    # 创建爬虫实例
    crawler = WeChatCrawler()
    
    # 执行搜索
    articles = crawler.search_articles(keyword, max_num)
    
    if articles:
        # 保存结果
        json_file = crawler.save_to_json()
        csv_file = crawler.save_to_csv()
        
        # 打印摘要
        crawler.print_summary()
        
        print(f"\n结果已保存到:")
        print(f"JSON文件: {json_file}")
        print(f"CSV文件: {csv_file}")
    else:
        print("没有找到任何文章，请检查关键词或网络连接")

if __name__ == "__main__":
    main()